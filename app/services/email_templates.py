"""The emails the system sends by itself, as templates the admin can change.

Every automatic email (registration confirmed, schedule change, reminder
before the first session, payment messages, quiz invitation) has an original
wording defined here. In "Email templates" the admin can change the text, add
a photo, attach documents or switch the email off. Their version is stored in
`email_templates` under the email's key; restoring the original removes it.

This module also holds what personalized emails share with automatic ones:
the {variables} and the code that turns a template into one candidate's email.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models.candidate import Candidate
from app.models.candidate_email import CandidateEmail
from app.models.email_file import EmailFile
from app.models.email_template import EmailTemplate
from app.models.registration import Registration, RegistrationStatus
from app.services import email_files, email_threads
from app.services.email_layout import STYLES, branding, clean_design, render_email, render_plain, strip_marks, text_to_html
from app.services.email_service import EmailConfigurationError, EmailDeliveryError, send_email
from app.services.schedule_utils import class_start_dt, describe_schedule_fr, format_date_fr, local_now
from app.services.settings_service import get_settings, parse_reminder_days

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# {variables}
# ------------------------------------------------------------------

# (variable, what it shows, sample used when there is no candidate to preview)
VARIABLES = [
    ("professor_contact", "“You can also ask your professor…” with their email (paid candidates in a class)",
     "Vous pouvez aussi poser vos questions à votre formateur, Nour Ben Youssef (nour@example.com)."),
    ("first_name", "First name", "Amira"),
    ("candidate_name", "Full name", "Amira Ben Salem"),
    ("program_name", "Program", "DevOps"),
    ("class_name", "Class", "DEVOPS-20261024-1"),
    ("start_date", "First session date", "samedi 24 octobre 2026"),
    ("start_time", "Session time", "18:00"),
    ("schedule", "Weekly schedule", "chaque samedi, 18:00–20:00"),
    ("professor", "Professor", "M. Trabelsi"),
    ("paid_amount", "Amount paid", "390 DT"),
    ("remaining_amount", "Amount left to pay", "0 DT"),
    ("rating_line", "What candidates think, in one line (empty while fewer than 3 gave stars)", "4,8/5 d'après 120 candidats"),
]
SAMPLE_CONTEXT = {name: sample for name, _, sample in VARIABLES}

SAMPLE_ROWS = [
    ("Formation", "DevOps"),
    ("Mode", "En ligne"),
    ("Classe", "DEVOPS-20261024-1"),
    ("Date de démarrage", "samedi 24 octobre 2026"),
    ("Heure de la première séance", "18:00"),
    ("Horaire", "chaque samedi, 18:00–20:00"),
    ("Durée", "12 semaines"),
    ("Formateur", "M. Trabelsi"),
]
SAMPLE_TOPICS = ["Introduction à DevOps", "Git et intégration continue", "Conteneurs avec Docker"]

_VARIABLE = re.compile(r"\{([a-z_]+)\}")
# "Bonjour ," when the candidate has no name on file.
_LONELY_COMMA = re.compile(r"(?m)^([^\W\d_]+)[ \t]+,")
_SPACES = re.compile(r"(?<=\S)[ \t]{2,}(?=\S)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_LINK = re.compile(r"^(https?://\S+|\{[a-z_]+\})$", re.IGNORECASE)


def money(value) -> str:
    amount = round(float(value or 0), 2)
    return f"{amount:.0f} DT" if amount == int(amount) else f"{amount:.2f} DT"


def main_registration(candidate: Candidate, registration_id: str | None = None) -> Registration | None:
    """The registration an email is about: the chosen one, else the most relevant."""
    active = [item for item in candidate.registrations if item.status != RegistrationStatus.CANCELLED]
    if registration_id:
        chosen = next((item for item in active if item.id == registration_id), None)
        if chosen:
            return chosen
    active.sort(
        key=lambda item: (item.class_group_id is not None, item.registration_date is not None, item.registration_date),
        reverse=True,
    )
    return active[0] if active else None


def program_name_of(registration: Registration) -> str:
    if registration.program:
        return registration.program.name
    return registration.program_name or "votre formation"


def context_for(candidate: Candidate, registration: Registration | None = None) -> dict:
    """The value of every {variable} for one candidate."""
    full_name = (candidate.full_name or "").strip()
    context = {
        "candidate_name": full_name,
        "first_name": full_name.split(" ")[0] if full_name else "",
        "program_name": "votre formation",
        "class_name": "votre classe",
        "start_date": "à confirmer",
        "start_time": "à confirmer",
        "schedule": "à confirmer",
        "professor": "votre formateur",
        "paid_amount": money(candidate.overall_paid_amount),
        "remaining_amount": money(candidate.overall_remaining_amount),
    }
    if registration is None:
        return context
    context["program_name"] = program_name_of(registration)
    context["paid_amount"] = money(registration.paid_amount)
    context["remaining_amount"] = money(registration.remaining_amount)
    class_group = registration.class_group
    if class_group:
        start = class_start_dt(class_group)
        context["class_name"] = class_group.name
        context["schedule"] = describe_schedule_fr(class_group)
        context["professor"] = class_group.professor_name or "votre formateur"
        if start:
            context["start_date"] = format_date_fr(start)
        if class_group.start_time:
            context["start_time"] = f"{class_group.start_time:%H:%M}"
    return context


def personalize(text: str | None, context: dict) -> str:
    """Replace {variables}; unknown ones are left as written so typos stay visible."""
    text = (text or "").replace("\r\n", "\n")   # text typed in a browser comes with Windows line ends
    return _VARIABLE.sub(lambda match: str(context.get(match.group(1), match.group(0))), text)


def unknown_variables(*texts: str, extra: tuple | list = ()) -> list[str]:
    known = {name for name, _, _ in VARIABLES} | {name for name, _, _ in extra}
    found = {name for text in texts for name in _VARIABLE.findall(text or "")}
    return sorted(found - known)


def _one_line(text: str) -> str:
    value = " ".join(text.split())
    stripped = value.lstrip(" ,")
    # A subject that began with a name the candidate does not have.
    return stripped[:1].upper() + stripped[1:] if stripped != value else value


# ------------------------------------------------------------------
# What every email is built from
# ------------------------------------------------------------------

def build(db: Session, *, subject: str, body: str, context: dict, title: str | None = None,
          closing: str | None = None, style: str = "brand", rows=None, topics=None,
          image: EmailFile | None = None, image_position: str = "top", attachments=(),
          cta_label: str | None = None, cta_url: str | None = None,
          lang: str = "fr", browser: bool = False, signed: bool = True, design: dict | None = None,
          stars: list | None = None) -> dict:
    """One candidate's email from a template: subject, plain text, HTML and files.

    `browser=True` makes the photo point at this server, for previews; an
    email that is sent carries the photo inside itself instead.
    """
    brand = branding(get_settings(db), lang)
    if not signed:
        brand = {**brand, "signature": ""}      # the text signs itself (the welcome written by the admin)
    final_subject = _one_line(personalize(subject, context))
    # A detail with no value must not leave "Bonjour ," or a double space behind.
    final_body = _SPACES.sub(" ", _LONELY_COMMA.sub(r"\1,", personalize(body, context))).strip()
    final_closing = _SPACES.sub(" ", personalize(closing, context)).strip()
    final_title = _one_line(personalize(title, context)) or final_subject or "9antra"
    label, url = personalize(cta_label, context).strip(), personalize(cta_url, context).strip()
    cta = (label, url) if label and url else None
    image_src = None
    if image is not None:
        image_src = email_files.url_of(image.id) if browser else email_files.cid_src(image)
    design = clean_design(design)
    banner = find_image(db, design.get("banner_id"))
    pictures = [picture for picture in (find_image(db, item) for item in design.get("gallery_ids") or []) if picture is not None]

    def src(picture):
        return email_files.url_of(picture.id) if browser else email_files.cid_src(picture)

    # The text version (also what the discussion shows) has no use for the bold marks.
    text = render_plain(
        text=_BOLD.sub(r"\1", strip_marks(final_body)) + (f"\n\n{stars_text(stars)}" if stars else ""), rows=rows, bullets=topics,
        bullets_title="Au programme :" if topics else None,
        cta=cta, closing=_BOLD.sub(r"\1", final_closing) or None, signature=brand["signature"],
    )
    html_body = render_email(
        title=final_title, body_html=text_to_html(final_body, design.get("accent") or brand["accent"]) + (stars_html(stars) if stars else ""),
        rows=rows, bullets=topics, bullets_title="Au programme :" if topics else None,
        closing_html=text_to_html(final_closing, design.get("accent") or brand["accent"]) if final_closing else "",
        cta=cta, style=style if style in STYLES else "brand", lang=lang,
        preheader=email_threads.snippet(strip_marks(final_body), 110),
        image_src=image_src, image_width=image.width if image is not None else None,
        image_position=image_position or "top", design=design,
        banner_src=src(banner) if banner is not None else None, gallery=[src(picture) for picture in pictures], **brand,
    )
    return {
        "subject": final_subject,
        "title": final_title,
        "signature": brand["signature"],
        "text": text,
        "html": html_body,
        "inline": [picture for picture in ([image] if image is not None else []) + ([banner] if banner is not None else []) + pictures],
        "files": list(attachments or []),
    }


STAR = chr(0x2B50)                  # the star emoji, shown the same in mail apps and on WhatsApp
STAR_WORDS = {1: "Mauvais", 2: "Décevant", 3: "Correct", 4: "Très bien", 5: "Excellent"}


def stars_html(links: list) -> str:
    """Five gold stars, each a link (1 to 5, left to right): a tap in the email opens their page with that rating."""
    import html as markup

    cells = "".join(
        f'<td align="center" style="padding:0 4px;"><a href="{markup.escape(url, quote=True)}" title="{value}/5 · {STAR_WORDS[value]}" '
        f'style="display:block;text-decoration:none;font-size:38px;line-height:1;color:#f5b301;">&#9733;</a>'
        f'<div style="font-size:11px;line-height:1.4;color:#77718c;margin-top:4px;">{value}</div></td>'
        for value, url in links
    )
    return ('<table role="presentation" align="center" cellpadding="0" cellspacing="0" style="margin:4px auto 6px;"><tr>'
            f'{cells}</tr></table><p style="margin:0 0 18px;text-align:center;font-size:13px;color:#77718c;">'
            '1 = décevant, 5 = excellent. Votre note est gardée dès que vous touchez une étoile.</p>')


def stars_text(links: list) -> str:
    """The same five stars in the text and on WhatsApp: one line per rating, its link after it."""
    lines = ["Votre note, en un geste :"]
    for value, url in sorted(links, reverse=True):
        lines.append(f"{STAR * value} {STAR_WORDS[value]} : {url}")
    return "\n".join(lines)


def check_design(db: Session, design: dict) -> None:
    """The banner and the photos of a design must be pictures that were added (not a document)."""
    for file_id in [design.get("banner_id"), *(design.get("gallery_ids") or [])]:
        if file_id and find_image(db, file_id) is None:
            raise ValueError("A photo of the design is no longer there: add it again.")


def find_image(db: Session, image_id: str | None) -> EmailFile | None:
    if not image_id:
        return None
    image = db.get(EmailFile, image_id)
    return image if image is not None and image.is_image else None


def check_extras(db: Session, *, image_id: str | None, attachment_ids, cta_label: str | None,
                 cta_url: str | None) -> tuple[EmailFile | None, list[EmailFile]]:
    """Validate the photo, the attached files and the button of an email."""
    image = find_image(db, image_id)
    if image_id and image is None:
        raise ValueError("The photo could not be found. Add it again.")
    wanted = email_files.parse_ids(attachment_ids)
    attachments = email_files.load(db, wanted)
    if len(attachments) != len(wanted):
        raise ValueError("One of the attached files could not be found. Attach it again.")
    email_files.check_total(attachments + ([image] if image else []))
    label, url = (cta_label or "").strip(), (cta_url or "").strip()
    if bool(label) != bool(url):
        raise ValueError("A button needs both a text and a link.")
    if url and not _LINK.match(url):
        raise ValueError("The button link must start with http:// or https://.")
    return image, attachments


# ------------------------------------------------------------------
# The automatic emails
# ------------------------------------------------------------------

@dataclass(frozen=True)
class AutoEmail:
    """One email the system sends by itself, with its original wording."""
    key: str
    name: str
    when: str
    group: str
    subject: str
    title: str
    body: str
    closing: str = ""
    style: str = "brand"
    details: bool = False       # can show the table describing the program and the class
    topics: bool = False        # lists what the program covers under that table
    switchable: bool = True     # sent without anyone clicking, so it can be switched off
    cta_label: str = ""
    cta_url: str = ""
    extra: tuple = ()           # (variable, what it shows, sample) known only to this email
    signed: bool = True         # False: the text carries its own sign-off, the usual signature is not added
    stars: bool = False         # five stars under the text, each a link: one tap gives the rating
    starts_off: bool = False    # off until the admin switches it on (the QR codes after the sessions: the admin chooses)


_CLASS_CLOSING = (
    "Si ce créneau ne vous convient pas, répondez à cet email et notre équipe vous proposera une autre classe."
)

AUTO_EMAILS: dict[str, AutoEmail] = {item.key: item for item in [
    AutoEmail(
        key="welcome", group="Registration and class",
        name="Welcome, just registered",
        when="Sent as soon as someone registers (the form or added by you), once per candidate.",
        subject="Bienvenue chez 9antra — {program_name}",
        title="Bienvenue chez 9antra",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Summer Camp (Formation + Stage + Encadrement)\n\n"
            "Contact: 58840064 (Call or WhatsApp)\n\n"
            "Notre équipe est là pour vous assister à chaque étape du processus.\n\n"
            "Pour plus d'information:\n"
            "https://drive.google.com/file/d/1pfE6BrUoRndWB4hRuulPIQ1lDQ-MyJ9P/view?usp=sharing"
        ),
        closing=(
            "Cordialement,\n\n"
            "L'équipe 9antra.tn - The Bridge\n"
            "Les Berges du Lac, Tunis & Sahloul Sousse\n"
            "Mobile: +216 58 840 064"
        ),
        signed=False,
    ),
    AutoEmail(
        key="enrollment", group="Registration and class",
        name="Registration confirmed",
        when="Sent as soon as a candidate has paid in full and has a place in a class.",
        subject="Inscription confirmée — {program_name}",
        title="Votre inscription est confirmée",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Nous vous confirmons la réception de votre paiement pour la formation « {program_name} ».\n\n"
            "Votre place est réservée. Voici les détails de votre programme :"
        ),
        closing="{next_step}",
        details=True, topics=True,
        extra=(("next_step", "What happens next (reminders, or the date to come)",
                "Vous recevrez un rappel J-7, J-3, J-1 avant la première séance."),),
    ),
    AutoEmail(
        key="class_scheduled", group="Registration and class",
        name="Start date confirmed",
        when="Sent to the whole class when it has enough participants and its start date is fixed.",
        subject="La date de démarrage est confirmée — {program_name}",
        title="La date de démarrage est confirmée",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Bonne nouvelle : votre classe est complète et la date de démarrage est maintenant fixée."
        ),
        closing=_CLASS_CLOSING, details=True,
    ),
    AutoEmail(
        key="class_professor", group="Registration and class",
        name="Your professor",
        when="Sent to the whole class when a professor takes it (by itself, or when you hand it over): who they are and how to write to them.",
        subject="Votre formateur pour {program_name}",
        title="Votre formateur",
        body=(
            "Bonjour {candidate_name},\n\n"
            "{professor} est votre formateur pour {program_name} (classe {class_name}).\n\n"
            "Pour lui poser vos questions :\n{professor_coordinates}"
        ),
        details=True,
        extra=(("professor_coordinates", "How to reach the professor (email, phone, or a reply to this email)",
                "Email : nour@example.com\nTéléphone / WhatsApp : 22 555 666\n"
                "Vos questions sur le cours peuvent aussi être envoyées en réponse à cet email : elles lui sont transmises."),),
    ),
    AutoEmail(
        key="class_rescheduled", group="Registration and class",
        name="Schedule update",
        when="Sent to the whole class when you change its date, its time or its trainer.",
        subject="Mise à jour de votre planning — {program_name}",
        title="Mise à jour de votre planning",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Le planning de votre classe a été mis à jour. Merci de noter les nouvelles informations ci-dessous."
        ),
        closing=_CLASS_CLOSING, details=True,
    ),
    AutoEmail(
        key="class_moved", group="Registration and class",
        name="Class change",
        when="Sent to a candidate when you move them to another class.",
        subject="Changement de classe — {program_name}",
        title="Changement de classe",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Vous avez été affecté(e) à une nouvelle classe. Voici vos nouvelles informations :"
        ),
        closing=_CLASS_CLOSING, details=True,
    ),
    AutoEmail(
        key="training_reminder", group="Registration and class",
        name="Reminder before the first session",
        when="Sent 7, 3 and 1 day before the first session (each class sets its own days), "
             "and when you click “Remind now”.",
        subject="J-{days_left} · {hype_title} — {program_name}",
        title="{hype_title}",
        body=(
            "Bonjour {candidate_name},\n\n"
            "{hype_line}\n\n"
            "**Votre première séance : {when}.**\n\n"
            "[box gold]\n"
            "Le conseil du jour : {prep_tip}"
        ),
        closing="Toute l'équipe a hâte de vous accueillir. À très vite !",
        details=True,
        extra=(
            ("days_left", "Days left before the first session", "3"),
            ("countdown", "The same, in words", "dans 3 jours"),
            ("when", "Date and time of the first session, in words", "le samedi 24 octobre 2026 à 18:00"),
            ("hype_title", "A headline that changes with the days left", "J-3 : on se prépare ensemble !"),
            ("hype_line", "An opening line that changes with the days left",
             "Plus que trois jours avant votre première séance de « DevOps ». C'est le moment de préparer le terrain !"),
            ("prep_tip", "A tip that changes with the days left",
             "préparez votre ordinateur (bien chargé), un cahier et deux ou trois questions : la première séance passe vite !"),
        ),
    ),
    AutoEmail(
        key="payment_reminder", group="Payment",
        name="Payment reminder",
        when="Sent by itself once, 24 hours (or what you chose) after a registration that is still unpaid: one email for "
             "everything the candidate owes. It is never repeated by itself. After three days without "
             "payment or answer, the dashboard suggests sending it again, and you can change the text first.",
        subject="Rappel de paiement — {program_name}",
        title="Finalisez votre inscription",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Nous vous rappelons que votre inscription à la formation « {program_name} » est en attente de paiement.\n\n"
            "Montant à régler : **{remaining_amount}**\n\n"
            "Nos tarifs sont mensuels : ce montant couvre le premier mois, puis chaque mois se règle avant de commencer.\n\n"
            "Dès réception du paiement, vous serez affecté(e) à une classe et vous recevrez la date "
            "et l'horaire de votre première séance."
        ),
        closing="Si vous avez déjà effectué le règlement, répondez simplement à cet email "
                "afin que notre équipe vérifie votre dossier.",
    ),
    AutoEmail(
        key="month_due", group="Payment",
        name="Continue with the next month?",
        when="Prices are for one month. Sent by itself once, some days before the end of each month of the program "
             "(Settings › Classes › Monthly payments), unless the next month is already paid: they choose to continue or to stop. "
             "A “oui” or “non” answer to this email counts too.",
        subject="{program_name} : vous continuez avec le mois {month_number} ?",
        title="Vous terminez le mois {previous_month} : on continue ?",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Bravo, vous arrivez au bout du mois {previous_month} de votre formation « {program_name} » ! "
            "Le mois {month_number} sur {months_total} commence le **{month_start}**.\n\n"
            "[box]\n"
            "Vous continuez ? Le mois {month_number} est de **{month_price}**, à régler avant cette date (virement ou espèces au centre ; "
            "envoyez-nous la photo du reçu par email ou sur WhatsApp).\n\n"
            "Dites-nous en un clic si vous continuez ou si vous vous arrêtez après ce mois, ou répondez simplement « oui » ou « non » à ce message."
        ),
        closing="Une question avant de décider ? Répondez à ce message, nous vous aidons.",
        cta_label="Je choisis", cta_url="{continue_link}",
        extra=(
            ("month_number", "The month concerned (2 for the second month)", "2"),
            ("months_total", "How many months the program lasts", "2"),
            ("month_start", "The first day of that month", "samedi 24 octobre 2026"),
            ("month_price", "The price of one month", "390 DT"),
            ("program_total", "What the whole program costs them", "780 DT"),
            ("previous_month", "The month that ends (1 for the first month)", "1"),
            ("continue_link", "Their link to say whether they continue", "https://…/month/…"),
        ),
    ),
    AutoEmail(
        key="month_paused", group="Payment",
        name="Month not paid: access paused",
        when="Sent once when a month of the program is still not paid some days after it started "
             "(Settings › Classes › Monthly payments): their session links and their professor's follow-up wait for the payment.",
        subject="Votre formation {program_name} est en pause",
        title="On vous attend pour la suite",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Le paiement du mois {month_number} de votre formation « {program_name} » (**{month_price}**) ne nous est pas encore parvenu.\n\n"
            "[box gold]\n"
            "Votre accès est en pause : vos liens de séance et le suivi de votre formateur reprennent dès réception du paiement.\n\n"
            "Envoyez-nous la photo du reçu par email ou sur WhatsApp, et vous reprenez aussitôt."
        ),
        closing="Une difficulté pour payer ? Répondez à ce message : nous trouverons une solution ensemble.",
        extra=(
            ("month_number", "The month concerned (2 for the second month)", "2"),
            ("months_total", "How many months the program lasts", "2"),
            ("month_start", "The first day of that month", "samedi 24 octobre 2026"),
            ("month_price", "The price of one month", "390 DT"),
            ("program_total", "What the whole program costs them", "780 DT"),
            ("previous_month", "The month that ends (1 for the first month)", "1"),
            ("continue_link", "Their link to say whether they continue", "https://…/month/…"),
        ),
    ),
    AutoEmail(
        key="month_received", group="Payment",
        name="Month paid: they continue",
        when="Sent when a payment is recorded for a candidate already in a class (a month of the program).",
        subject="Paiement reçu — {program_name}, mois {month_number}",
        title="Merci, vous continuez !",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Nous avons bien reçu votre paiement pour « {program_name} ». Le mois {month_number} sur {months_total} est réglé : "
            "vous continuez votre formation comme prévu.\n\n"
            "Montant réglé au total : **{paid_amount}**"
        ),
        closing="À très vite en séance !",
        extra=(
            ("month_number", "The month concerned (2 for the second month)", "2"),
            ("months_total", "How many months the program lasts", "2"),
            ("month_start", "The first day of that month", "samedi 24 octobre 2026"),
            ("month_price", "The price of one month", "390 DT"),
            ("program_total", "What the whole program costs them", "780 DT"),
            ("previous_month", "The month that ends (1 for the first month)", "1"),
            ("continue_link", "Their link to say whether they continue", "https://…/month/…"),
        ),
    ),
    AutoEmail(
        key="payment_partial", group="Payment",
        name="Partial payment recorded",
        when="Sent when you record a payment and a balance is still due.",
        subject="Paiement partiel enregistré — {program_name}",
        title="Votre paiement est enregistré",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Nous avons bien enregistré votre paiement partiel pour la formation « {program_name} ».\n\n"
            "Montant réglé : **{paid_amount}**\n"
            "Montant restant : **{remaining_amount}**\n\n"
            "L'affectation à une classe pourra être finalisée après le règlement complet du montant restant."
        ),
        closing="Si vous avez déjà effectué le règlement, vous pouvez répondre à cet email "
                "afin que notre équipe vérifie votre dossier.",
    ),
    AutoEmail(
        key="payment_received", group="Payment",
        name="Payment received, class to come",
        when="Sent when a candidate has paid in full but could not be placed in a class yet.",
        subject="Confirmation de paiement — {program_name}",
        title="Votre paiement est confirmé",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Nous vous confirmons la réception du paiement complet pour votre formation « {program_name} ».\n\n"
            "Notre équipe finalise votre affectation à une classe. Vous recevrez la date et l'horaire "
            "de votre première séance par email."
        ),
        details=True, topics=True,
    ),
    AutoEmail(
        key="quiz_invitation", group="Quiz",
        name="Level check",
        when="Sent to a candidate who has just paid in full, to know where they start from before their "
             "program begins, and when you send it from the Level checks page. Switching it off only stops "
             "the automatic sending.",
        subject="{first_name}, où en êtes-vous avant de commencer {program_name} ?",
        title="Votre point de départ",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Avant le début de votre formation « {program_name} », nous aimerions savoir où vous en êtes "
            "aujourd'hui.\n\n"
            "Quelques questions, cinq minutes : d'abord vous, puis les sujets du programme, puis quelques "
            "questions du plus simple au plus avancé. Il n'y a pas de note, et « Je ne sais pas encore » "
            "est une vraie réponse."
        ),
        closing="Vos réponses sont lues par votre formateur : elles lui permettent d'adapter le rythme "
                "dès la première séance.",
        cta_label="Commencer", cta_url="{quiz_link}",
        extra=(
            ("quiz_link", "The candidate's private link to their level check", "https://9antra.tn/level"),
        ),
    ),
    AutoEmail(
        key="level_reminder", group="Quiz",
        name="Level check: the reminder",
        when="Sent once, by itself, to a candidate who received their level check two days ago and has not "
             "answered. Never a second time. Switch it off to stop these reminders.",
        subject="{first_name}, cinq minutes pour nous dire où vous en êtes",
        title="Il nous manque vos réponses",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Il y a quelques jours, nous vous avons envoyé un court questionnaire avant le début de votre "
            "formation « {program_name} ». Nous n'avons pas encore vos réponses.\n\n"
            "Il prend cinq minutes, il n'y a pas de note, et « Je ne sais pas encore » est une vraie réponse. "
            "Vos réponses permettent à votre formateur d'adapter le rythme dès la première séance."
        ),
        closing="C'est le seul rappel que vous recevrez à ce sujet.",
        cta_label="Répondre maintenant", cta_url="{quiz_link}",
        extra=(
            ("quiz_link", "The candidate's private link to their level check", "https://9antra.tn/level"),
        ),
    ),
    AutoEmail(
        key="session_link", group="Registration and class",
        name="Your link to the session",
        when="Sent to each candidate one hour before a session of their class, and when you press “Send each "
             "candidate their own link” on the presence sheet. The link is theirs alone: it lets them into the "
             "meeting and notes when they arrived. Switching it off only stops the automatic sending.",
        subject="{first_name}, votre lien pour la séance de {session_date}",
        title="Votre séance, {session_date}",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Votre prochaine séance de « {program_name} » a lieu **{session_date}**, {session_hours}.\n\n"
            "Au programme : {session_topic}.\n\n"
            "Le bouton ci-dessous vous fait entrer dans la réunion. La salle ouvre trente minutes avant le début."
        ),
        closing="Ce lien est personnel : il note votre arrivée. Merci de ne pas le transmettre.",
        cta_label="Entrer dans la séance", cta_url="{join_link}",
        extra=(
            ("join_link", "The candidate's own link to the meeting", "https://9antra.tn/join"),
            ("session_date", "Day of the session", "samedi 17 octobre"),
            ("session_hours", "Hours of the session", "09:00 – 13:00"),
            ("session_topic", "What the session is about", "Conteneurs avec Docker"),
        ),
    ),
    AutoEmail(
        key="session_reminder", group="Registration and class",
        name="Reminder before each session",
        when="Sent to each candidate some time before every session of their class: 24 hours by default (the day "
             "before); change the time (minutes, hours or days) on the Reminders page. Once per session and candidate. "
             "Rewrite it, switch it off, or put the original back here.",
        subject="{first_name}, rappel : votre séance de {session_date}",
        title="Votre prochaine séance",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Petit rappel : votre prochaine séance de « {program_name} » a lieu **{session_date}**, {session_hours}.\n\n"
            "[box]\n**Au programme**\n{session_topic}\n\n"
            "[box gold]\n**Où**\n{session_place}\n\n"
            "Pensez à venir avec votre ordinateur chargé et vos questions de la dernière séance."
        ),
        closing="Un empêchement ? Répondez simplement à cet email pour prévenir votre formateur.",
        extra=(
            ("session_date", "Day of the session", "samedi 17 octobre"),
            ("session_hours", "Hours of the session", "09:00 – 13:00"),
            ("session_topic", "What the session is about", "Conteneurs avec Docker"),
            ("session_place", "Where it takes place", "en ligne : votre lien personnel arrive une heure avant la séance"),
            ("class_name", "The class", "DevOps · Groupe A"),
        ),
    ),
    AutoEmail(
        key="next_program_wait", group="Registration and class",
        name="A second program, after the first",
        when="Sent once to a candidate who pays for a program while they follow another class: one program at a "
             "time, so they start the new one in a class some days after their class ends (Settings, Classes), and are "
             "asked whether that suits them. Their answer arrives in the Inbox. When they are in the first month of the "
             "program they follow, it also links to a calendar where they choose the month the new one starts. When the "
             "hours of the two programs clash, it says so, with both schedules.",
        subject="{first_name}, votre formation {program_name} après {current_program} ?",
        title="Une formation après l'autre",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Merci pour votre inscription à « {program_name} ». Vous suivez déjà « {current_program} » "
            "{current_end}.\n\n"
            "Pour que vous puissiez suivre chacune entièrement, nos candidats suivent une formation à la fois : "
            "« {program_name} » commencera dans une classe qui démarre environ {gap_days} jours après la fin de "
            "« {current_program} », avec un formateur disponible à ce moment-là. Vous recevrez sa date et ses "
            "horaires dès que vous y serez inscrit(e).\n\n"
            "Cela vous convient-il ? Répondez simplement à cet email : oui, ou dites-nous ce que vous préférez."
        ),
        closing="Sans réponse de votre part, votre place est réservée pour la prochaine classe après la fin de votre formation en cours.",
        extra=(
            ("current_program", "The program they follow now", "DevOps"),
            ("current_end", "Until when", "jusqu'au 28 novembre"),
            ("gap_days", "Days between the two programs", "10"),
        ),
    ),
    AutoEmail(
        key="weekly_questions", group="Quiz",
        name="Weekly questions",
        when="Sent to each candidate of every running class, every week, by itself after the week's session (always on); "
             "also when you send them from the class's course page.",
        switchable=False,
        subject="{first_name}, vos questions de la semaine {week_number} — {program_name}",
        title="Qu'avez-vous retenu cette semaine ?",
        body=(
            "Bonjour {candidate_name},\n\n"
            "La semaine {week_number} de votre formation « {program_name} » portait sur : **{week_topic}**.\n\n"
            "Nous vous avons préparé {questions_count} questions courtes sur ce qui a été vu en cours. "
            "Elles prennent quelques minutes et nous aident à savoir ce qui est acquis et ce qu'il faut revoir ensemble."
        ),
        closing="Ce n'est pas un examen : répondez sans vos notes, le résultat et les explications "
                "s'affichent dès l'envoi de vos réponses.",
        cta_label="Répondre aux questions", cta_url="{questions_link}",
        extra=(
            ("week_number", "Number of the week", "3"),
            ("week_topic", "What the week was about", "Conteneurs avec Docker"),
            ("questions_count", "How many questions the candidate gets", "5"),
            ("questions_link", "The candidate's private link to the questions", "https://9antra.tn/learn"),
        ),
    ),
    AutoEmail(
        key="weekly_letter", group="Quiz",
        name="The weekly letter",
        when="Every Monday morning, to each candidate of a running class: their sessions of the week and the questions still "
             "waiting for their answer, in one message. A candidate gets at most 4 automatic messages in seven days: past "
             "that, the week's questions, the questions after a session and the review request wait for this letter.",
        subject="{first_name}, votre semaine — {program_name}",
        title="Votre semaine en un message",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Voici tout ce qui vous concerne cette semaine, réuni en un seul message.\n\n"
            "{week_sessions}\n\n"
            "{waiting}"
        ),
        closing="Une question ? Répondez simplement à cet email.",
        extra=(
            ("week_sessions", "The candidate's sessions of the week", "**Vos séances cette semaine**\n- lundi 3 novembre, 18:00 – 21:00 : Docker"),
            ("waiting", "The questions still waiting for their answer, and what was kept for the letter",
             "**Ce qui attend votre réponse**\n- Les questions de la semaine 2 : https://9antra.tn/learn"),
        ),
    ),
    AutoEmail(
        key="session_check", group="Quiz",
        name="After each session: what was learnt",
        when="Sent to each candidate of a class some hours after each session (24 by default: Settings, Classes), with a few "
             "questions about what the session covered. Their answers show next to their presence.",
        subject="{first_name}, qu'avez-vous retenu de la séance du {session_date} ?",
        title="Votre séance en quelques questions",
        body=(
            "Bonjour {candidate_name},\n\n"
            "La séance du {session_date} de votre formation « {program_name} » portait sur : **{session_topic}**.\n\n"
            "Voici {questions_count} questions courtes sur ce qui a été vu. Elles prennent deux minutes et nous aident à "
            "savoir ce qui est acquis et ce qu'il faut revoir avec votre formateur."
        ),
        closing="Ce n'est pas un examen : répondez sans vos notes, le résultat et les explications s'affichent dès l'envoi.",
        switchable=False,
        cta_label="Répondre aux questions", cta_url="{questions_link}",
        extra=(
            ("session_date", "Day of the session", "24/10"),
            ("session_topic", "What the session was about", "Conteneurs avec Docker"),
            ("questions_count", "How many questions the candidate gets", "4"),
            ("questions_link", "The candidate's private link to the questions", "https://9antra.tn/learn"),
        ),
    ),
    AutoEmail(
        key="feedback_request", group="Registration and class",
        name="Your opinion at the end",
        when="Sent to each candidate when their class is completed, or when you ask from the class's page: "
             "how many stars they give the program, and a few words. What they answer is read and shown "
             "on the class's page.",
        subject="{first_name}, votre avis sur la formation {program_name}",
        title="Comment s'est passée votre formation ?",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Votre formation « {program_name} » se termine : bravo pour le chemin parcouru !\n\n"
            "Dix secondes suffisent : touchez une étoile ci-dessous, c'est tout. Un mot ensuite, seulement si vous le voulez."
        ),
        closing="",
        style="letter", stars=True,
        cta_label="Donner mon avis", cta_url="{feedback_link}",
        extra=(
            ("feedback_link", "The candidate's private link to give their opinion", "https://9antra.tn/feedback"),
            ("facebook_link", "Where reviews are left on your Facebook page", "https://www.facebook.com/9antra.tn/reviews"),
        ),
    ),
    AutoEmail(
        key="success_review", group="Registration and class",
        name="Congratulations on a success",
        when="Sent when you celebrate a candidate's success from their page (an internship, a PFE, a certification, a "
             "job): congratulations, and, at that happy moment, would they tell it on Google or Facebook.",
        subject="Félicitations {first_name} !",
        title="Bravo pour {success} !",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Nous venons d'apprendre la nouvelle : {success}. Toute l'équipe est fière de vous, félicitations !\n\n"
            "Accepteriez-vous de partager votre expérience ? Quelques mots sur Google ou Facebook aident d'autres personnes "
            "à franchir le pas, comme vous l'avez fait."
        ),
        closing="Sur Facebook : {facebook_link}",
        style="letter", switchable=False,
        cta_label="Partager sur Google", cta_url="{google_link}",
        extra=(
            ("success", "What they succeeded in", "un stage chez Vermeg"),
            ("google_link", "Where reviews are left on Google (Settings, Your centre), or Facebook without it", "https://g.page/r/9antra/review"),
            ("facebook_link", "Where reviews are left on your Facebook page", "https://www.facebook.com/9antra.tn/reviews"),
            ("feedback_link", "The candidate's private link to give their opinion", "https://9antra.tn/feedback"),
        ),
    ),
    AutoEmail(
        key="session_qr", group="Registration and class",
        name="After each session: rate it (QR code)",
        when="Sent to each candidate who was there, some time after each session ends (Reminders, its timer): a QR code "
             "and a link to give the session's stars and a few words in ten seconds. The class's page shows each session's stars. "
             "Off until you switch it on.",
        subject="{first_name}, comment s'est passée la séance ?",
        title="Votre avis sur la séance du {session_date}",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Merci pour votre présence à la séance « {session_topic} » de **{program_name}**.\n\n"
            "Dix secondes : scannez le QR code ci-dessous ou touchez le bouton, donnez vos étoiles et, si vous voulez, un mot. "
            "Votre formateur voit ce qui a plu et ce qui est à revoir."
        ),
        closing="",
        style="letter", starts_off=True,
        cta_label="Noter la séance", cta_url="{rating_link}",
        extra=(
            ("rating_link", "The candidate's private link to rate the session", "https://9antra.tn/rate/…"),
            ("session_date", "The day of the session", "samedi 21 novembre"),
            ("session_topic", "What the session was about", "Les boucles"),
        ),
    ),
    AutoEmail(
        key="review_qr", group="Registration and class",
        name="After the last session: the review QR code",
        when="Sent some time after the class's last session ends (Reminders, its timer) to each candidate who has not given "
             "their review yet: the QR code of their own review page. Their professor gets the class's QR link to share. "
             "Off until you switch it on.",
        subject="{first_name}, votre avis en un scan",
        title="Votre formation est terminée : votre avis ?",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Votre formation « {program_name} » vient de se terminer : bravo pour le chemin parcouru !\n\n"
            "Scannez le QR code ci-dessous ou touchez le bouton : vos étoiles d'abord, un mot ensuite si vous le voulez."
        ),
        closing="",
        style="letter", starts_off=True,
        cta_label="Donner mon avis", cta_url="{feedback_link}",
        extra=(
            ("feedback_link", "The candidate's private link to give their opinion", "https://9antra.tn/opinion/…"),
        ),
    ),
    AutoEmail(
        key="certificate", group="Registration and class",
        name="The certificate, with its QR code",
        when="Sent some time after the class's last session (Reminders, its timer), once the program is paid in full: the "
             "certificate in PDF, with a QR code anyone can scan to check it is genuine. Someone who still owes gets it when "
             "they pay. Off until you switch it on.",
        subject="Votre certificat {program_name}",
        title="Félicitations {first_name} !",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Vous avez terminé la formation « {program_name} » : toute l'équipe vous félicite !\n\n"
            "[box gold]\nVotre certificat est joint à ce message (PDF). Son QR code permet à un employeur ou à une école de vérifier "
            "en un scan qu'il est authentique.\n\n"
            "Partagez-le sur LinkedIn : c'est votre réussite."
        ),
        closing="Vérification : {certificate_link}",
        style="letter", starts_off=True,
        cta_label="Voir mon certificat", cta_url="{certificate_link}",
        extra=(
            ("certificate_link", "Where anyone checks the certificate", "https://9antra.tn/certificate/9A-…"),
            ("certificate_code", "The certificate's code", "9A-K7PQ-M2XD-R8WN"),
        ),
    ),
    AutoEmail(
        key="sessions_done", group="Payment",
        name="Sessions done: complete the payment and keep going",
        when="Sent once, some time after a candidate's last paid session (the end of their month, or of the program) when "
             "what comes next is not paid: bravo for the sessions done, what is left to pay, and the next sessions waiting. "
             "Not sent when they already said they continue or stop, or have paid.",
        subject="Bravo {first_name}, vos séances sont terminées !",
        title="Bravo, on continue ?",
        body=(
            "Bonjour {candidate_name},\n\n"
            "Vous avez suivi vos séances de **{program_name}** ({sessions_done}) : bravo pour votre régularité !\n\n"
            "[box]\nIl reste **{amount_due}** à régler. {next_step}\n\n"
            "Chaque séance vous rapproche de votre objectif : nous vous attendons pour la suite ! Envoyez-nous la photo du reçu par "
            "email ou sur WhatsApp, ou passez au centre."
        ),
        closing="Une question sur le paiement ? Répondez à ce message, nous vous aidons.",
        cta_label="Je continue", cta_url="{continue_link}",
        extra=(
            ("sessions_done", "How many sessions they followed", "8 séances"),
            ("amount_due", "What is left to pay to continue", "390 DT"),
            ("next_step", "What comes next (the next month and its first session, or the certificate)", "Le mois 2 commence le samedi 5 décembre."),
            ("continue_link", "Their link to say they continue (when a next month comes)", "https://…/month/…"),
        ),
    ),
]}


@dataclass
class Template:
    """An automatic email as it is sent today: the admin's version, or the original."""
    spec: AutoEmail
    subject: str
    title: str
    body: str
    closing: str
    style: str
    show_details: bool = True
    is_active: bool = True
    image_id: str | None = None
    image_position: str = "top"
    attachment_ids: list[str] = field(default_factory=list)
    cta_label: str = ""
    cta_url: str = ""
    customized: bool = False
    updated_at: object = None
    channel: str = "auto"           # auto (as chosen above the inbox) | both (email and WhatsApp) | whatsapp (first)
    design: dict = field(default_factory=dict)      # email_layout.clean_design: banner, photos, colour, font, button…

    @property
    def key(self) -> str:
        return self.spec.key

    @property
    def sends_itself(self) -> bool:
        return self.is_active or not self.spec.switchable


def _differs(spec: AutoEmail, row: EmailTemplate) -> bool:
    return ((row.subject or "") != spec.subject or (row.title or "") != (spec.title or "") or (row.body or "").strip() != spec.body.strip()
            or (row.closing or "") != (spec.closing or "") or (row.style or spec.style) != spec.style or bool(row.image_id)
            or bool(email_files.parse_ids(row.attachment_ids)) or (row.cta_label or "") != (spec.cta_label or "")
            or (row.cta_url or "") != (spec.cta_url or "") or bool(clean_design(getattr(row, "design", None)))
            or (row.channel or "auto") not in ("auto", "email") or row.show_details is False)


def _from_row(spec: AutoEmail, row: EmailTemplate | None) -> Template:
    if row is None:
        return Template(
            spec=spec, subject=spec.subject, title=spec.title, body=spec.body, closing=spec.closing,
            style=spec.style, cta_label=spec.cta_label, cta_url=spec.cta_url, is_active=not spec.starts_off,
        )
    return Template(
        spec=spec, subject=row.subject, title=row.title or "", body=row.body, closing=row.closing or "",
        style=row.style if row.style in STYLES else spec.style,
        show_details=row.show_details is not False, is_active=row.is_active is not False,
        image_id=row.image_id, image_position=row.image_position or "top",
        attachment_ids=email_files.parse_ids(row.attachment_ids),
        cta_label=row.cta_label or "", cta_url=row.cta_url or "",
        customized=_differs(spec, row), updated_at=row.updated_at,
        channel=row.channel if row.channel in ("both", "whatsapp") else "auto",     # "email" before 19 Oct meant the same
        design=clean_design(getattr(row, "design", None)),
    )


def get(db: Session, key: str) -> Template:
    spec = AUTO_EMAILS[key]
    return _from_row(spec, db.query(EmailTemplate).filter(EmailTemplate.key == key).first())


def all_templates(db: Session) -> list[Template]:
    rows = {row.key: row for row in db.query(EmailTemplate).filter(EmailTemplate.key.isnot(None)).all()}
    return [_from_row(spec, rows.get(key)) for key, spec in AUTO_EMAILS.items()]


def is_on(db: Session, key: str) -> bool:
    """Whether the system still sends this email by itself."""
    return get(db, key).sends_itself


def variables_for(key: str) -> list[tuple[str, str, str]]:
    return VARIABLES + list(AUTO_EMAILS[key].extra)


def save(db: Session, key: str, *, subject: str, body: str, title: str = "", closing: str = "",
         style: str = "brand", show_details: bool = True, is_active: bool = True,
         image_id: str | None = None, image_position: str = "top", attachment_ids=None,
         cta_label: str = "", cta_url: str = "", channel: str = "auto", design=None) -> EmailTemplate:
    """Keep the admin's version of an automatic email."""
    spec = AUTO_EMAILS[key]
    if not (subject or "").strip() or not (body or "").strip():
        raise ValueError("An email needs a subject and a text.")
    unknown = unknown_variables(subject, title, body, closing, cta_label, cta_url, extra=spec.extra)
    if unknown:
        raise ValueError(
            "Unknown detail: " + ", ".join("{" + name + "}" for name in unknown)
            + ". Use the buttons under the text to insert valid ones."
        )
    image, attachments = check_extras(
        db, image_id=image_id, attachment_ids=attachment_ids, cta_label=cta_label, cta_url=cta_url,
    )

    row = db.query(EmailTemplate).filter(EmailTemplate.key == key).first()
    was_on = (row.is_active is not False) if row is not None else not spec.starts_off
    if is_active and not was_on:
        from app.services import after_sessions

        if key in after_sessions.KINDS:
            after_sessions.mark_since(db, key, again=True)      # on from now: what ended while it was off is not sent
    if row is None:
        row = EmailTemplate(key=key)
        db.add(row)
    row.name = spec.name
    row.subject = " ".join(subject.split())[:200]
    row.title = " ".join((title or "").split())[:120] or None
    row.body = body.strip()
    row.closing = (closing or "").strip() or None
    row.style = style if style in STYLES else spec.style
    row.show_details = bool(show_details)
    row.is_active = bool(is_active) or not spec.switchable
    row.image_id = image.id if image else None
    row.image_position = "bottom" if image_position == "bottom" else "top"
    row.attachment_ids = json.dumps([file.id for file in attachments]) if attachments else None
    row.cta_label = (cta_label or "").strip()[:80] or None
    row.cta_url = (cta_url or "").strip()[:500] or None
    row.channel = channel if channel in ("auto", "both", "whatsapp") else "auto"
    design = clean_design(design)
    check_design(db, design)
    row.design = json.dumps(design) if design else None
    db.flush()
    return row


def set_active(db: Session, key: str, on: bool) -> None:
    """Switch an automatic email on or off without touching its words (the original stays the original)."""
    spec = AUTO_EMAILS[key]
    row = db.query(EmailTemplate).filter(EmailTemplate.key == key).first()
    was_on = (row.is_active is not False) if row is not None else not spec.starts_off
    if on and not was_on:
        from app.services import after_sessions

        if key in after_sessions.KINDS:
            after_sessions.mark_since(db, key, again=True)      # on from now: what ended while it was off is not sent
    if row is None:
        if on and not spec.starts_off:
            return
        row = EmailTemplate(key=key, name=spec.name, subject=spec.subject, title=spec.title or None, body=spec.body,
                            closing=spec.closing or None, style=spec.style, show_details=True,
                            cta_label=spec.cta_label or None, cta_url=spec.cta_url or None)
        db.add(row)
    row.is_active = bool(on) or not spec.switchable
    db.flush()


def design_files(db: Session, design: dict | None) -> dict:
    """The photos of a design, for its editor: {file id: {"url", "name"}}."""
    found = {}
    design = clean_design(design)
    for file_id in [design.get("banner_id"), *(design.get("gallery_ids") or [])]:
        image = find_image(db, file_id)
        if image is not None:
            found[image.id] = {"url": email_files.url_of(image.id), "name": image.filename}
    return found


def reset(db: Session, key: str) -> bool:
    """Go back to the original wording. Returns whether there was anything to remove."""
    rows = db.query(EmailTemplate).filter(EmailTemplate.key == key).all()
    for row in rows:
        db.delete(row)
    db.flush()
    return bool(rows)


# ------------------------------------------------------------------
# Details computed for each candidate
# ------------------------------------------------------------------

_MODE_LABELS_FR = {
    "online": "En ligne",
    "a distance": "En ligne",
    "à distance": "En ligne",
    "onsite": "Présentiel",
    "presentiel": "Présentiel",
    "présentiel": "Présentiel",
    "recording": "Enregistrements",
}


def topics_of(registration: Registration, limit: int = 8) -> list[str]:
    class_group = registration.class_group
    topics = []
    if class_group and class_group.sessions:
        ordered = sorted(class_group.sessions, key=lambda item: (item.session_date, item.week_number or 0))
        topics = [session.topic for session in ordered if session.topic]
    elif registration.program:
        for level in registration.program.levels:
            topics.extend(week.topic_title for week in level.weeks if week.topic_title)
    return topics[:limit]


def detail_rows(db: Session, registration: Registration) -> list[tuple[str, str]]:
    """Label/value pairs describing the program and the class, in French."""
    class_group = registration.class_group
    mode = _MODE_LABELS_FR.get((registration.delivery_mode or "online").strip().lower(), "En ligne")
    rows = [("Formation", program_name_of(registration)), ("Mode", mode)]
    if not class_group:
        rows.append(("Classe", "en cours d'affectation"))
        return rows

    start = class_start_dt(class_group)
    rows.append(("Classe", class_group.name))
    if start:
        rows.append(("Date de démarrage", format_date_fr(start)))
        rows.append((
            "Heure de la première séance",
            f"{class_group.start_time:%H:%M}" if class_group.start_time else "à confirmer",
        ))
    else:
        enrolled = (
            db.query(Registration)
            .filter(
                Registration.class_group_id == class_group.id,
                Registration.status != RegistrationStatus.CANCELLED,
            )
            .count()
        )
        rows.append((
            "Date de démarrage",
            f"dès que le groupe atteint {class_group.min_students_to_start} participants, dans la première semaine d'un mois "
            f"({enrolled} inscrit(s) actuellement) — la date et l'heure exactes vous seront envoyées par email",
        ))
    rows.append(("Horaire", describe_schedule_fr(class_group)))
    rows.append(("Durée", f"{class_group.total_weeks or 12} semaines"))
    rows.append(("Formateur", class_group.professor_name or "sera communiqué prochainement"))
    if class_group.room and mode == "Présentiel":
        rows.append(("Salle", class_group.room))
    return rows


def _next_step(class_group) -> str:
    if class_group is None:
        return "Nous vous enverrons tous les détails de votre classe par email."
    start = class_start_dt(class_group)
    from app.services.settings_service import parse_reminder_offsets

    offsets = parse_reminder_offsets(class_group.reminder_days)
    if start and offsets:
        return f"Vous recevrez un rappel {', '.join(item.label('fr') for item in offsets)} avant la première séance."
    if start:
        return "Nous vous attendons à la première séance."
    return "Nous vous enverrons la date et l'heure exactes dès que le démarrage est confirmé."


def _countdown(class_group) -> dict | None:
    start = class_start_dt(class_group) if class_group else None
    if not start:
        return None
    days_left = max(0, (start.date() - local_now().date()).days)
    at_time = f" à {class_group.start_time:%H:%M}" if class_group.start_time else ""
    if days_left == 0:
        when, countdown = f"aujourd'hui{at_time}", "aujourd'hui"
    elif days_left == 1:
        when, countdown = f"demain{at_time}", "demain"
    else:
        when, countdown = f"le {format_date_fr(start)}{at_time}", f"dans {days_left} jours"
    return {"days_left": str(days_left), "when": when, "countdown": countdown, **hype(days_left, class_group)}


def hype(days_left: int, class_group=None) -> dict:
    """What makes a reminder before the first session lively: a headline, a line and a tip for this very day."""
    program = class_group.program.name if class_group is not None and getattr(class_group, "program", None) else "votre formation"
    if days_left <= 0:
        return {"hype_title": "C'est aujourd'hui, on y va !",
                "hype_line": f"Le grand jour est arrivé : votre aventure « {program} » commence aujourd'hui. Toute l'équipe vous attend !",
                "prep_tip": "connectez-vous ou arrivez dix minutes avant le début : le premier pas est le plus beau."}
    if days_left == 1:
        return {"hype_title": "C'est demain !",
                "hype_line": f"Demain, vous écrivez la première page de « {program} ». On a tout préparé pour que ce soit un super départ.",
                "prep_tip": "ce soir, vérifiez votre connexion (ou votre trajet), posez votre matériel près de la porte et dormez bien : demain, on commence fort !"}
    if days_left <= 3:
        return {"hype_title": f"J-{days_left} : on se prépare ensemble !",
                "hype_line": f"Plus que {days_left} jours avant votre première séance de « {program} ». C'est le moment de préparer le terrain !",
                "prep_tip": "préparez votre ordinateur (bien chargé), un cahier et deux ou trois questions : la première séance passe vite !"}
    if days_left <= 7:
        return {"hype_title": "Plus qu'une semaine avant le grand départ !",
                "hype_line": f"Dans {days_left} jours, votre aventure « {program} » commence. Nous avons hâte de vous rencontrer !",
                "prep_tip": "bloquez dès maintenant le créneau dans votre agenda et parlez-en autour de vous : on apprend mieux quand on est attendu."}
    return {"hype_title": f"Plus que {days_left} jours !",
            "hype_line": f"Votre formation « {program} » approche à grands pas. Gardez la date en tête !",
            "prep_tip": "notez la date de la première séance dans votre agenda, avec une alarme la veille."}


def _likely_registration(key: str, candidate: Candidate) -> Registration | None:
    """For a preview, where no registration is given: the one this email would be about."""
    if key in ("payment_reminder", "payment_partial"):
        owing = [
            item for item in candidate.registrations
            if item.status != RegistrationStatus.CANCELLED and item.remaining_amount > 0
        ]
        if key == "payment_partial":
            owing = [item for item in owing if item.paid_amount] or owing
        if owing:
            return owing[0]
    return main_registration(candidate)


def computed_values(key: str, registration: Registration | None) -> dict | None:
    """Values only this email knows. None means the email cannot be written yet
    (a reminder for a class that has no start date)."""
    class_group = registration.class_group if registration else None
    if key == "enrollment":
        return {"next_step": _next_step(class_group)}
    if key == "training_reminder":
        return _countdown(class_group)
    if key in ("month_due", "month_paused", "month_received"):
        from app.services import monthly

        return monthly.values(registration, key)
    return {}


# ------------------------------------------------------------------
# Rendering and sending
# ------------------------------------------------------------------

# The registration and class emails: a paid candidate is told there that they can ask their professor.
_PROFESSOR_KEYS = {"enrollment", "class_scheduled", "class_rescheduled", "class_moved", "training_reminder", "session_link", "session_reminder"}


def render_auto(db: Session, key: str, *, candidate: Candidate | None = None,
                registration: Registration | None = None, values: dict | None = None,
                template: Template | None = None, overrides: dict | None = None,
                browser: bool = False, preview: bool | None = None, picture=None, extra_files=None) -> dict | None:
    """One automatic email, for a candidate or (without one) with sample details.

    `values` gives the details the caller knows (the quiz link), `overrides`
    replaces the subject or the text for this one email. `preview` (on by
    default with `browser`) fills what a candidate does not have yet with
    samples; without it this returns None when a real email cannot be
    written, see `computed_values`.
    """
    template = template or get(db, key)
    spec = template.spec
    samples = {name: sample for name, _, sample in spec.extra}
    preview = browser if preview is None else preview

    if candidate is not None:
        registration = registration or _likely_registration(key, candidate)
        context = context_for(candidate, registration)
        computed = computed_values(key, registration)
        if computed is None:
            if not preview:
                return None
            computed = {}
        if preview:
            context.update(samples)
        context.update(computed)
        rows = detail_rows(db, registration) if registration else []
        topics = topics_of(registration) if registration else []
    else:
        context = {**SAMPLE_CONTEXT, **samples}
        rows, topics = list(SAMPLE_ROWS), list(SAMPLE_TOPICS)
    if candidate is not None:
        from app.services import program_feedback

        context["rating_line"] = program_feedback.rating_line(db)
    context.update(values or {})
    stars = None
    if spec.stars:
        stars = context.get("star_links") or [(value, f"{context.get('feedback_link') or 'https://9antra.tn/feedback'}?stars={value}")
                                              for value in (1, 2, 3, 4, 5)]

    show_details = spec.details and template.show_details
    if show_details and spec.topics:
        paid = registration.paid_amount if registration else 390
        if paid:
            rows.append(("Montant réglé", money(paid)))

    fields = {
        "subject": template.subject, "title": template.title, "body": template.body,
        "cta_label": template.cta_label, "cta_url": template.cta_url,
    }
    fields.update({name: value for name, value in (overrides or {}).items() if name in fields})
    closing = template.closing
    if candidate is not None:
        context["professor_contact"] = ""
    if candidate is not None and key in _PROFESSOR_KEYS:
        # In the registration and class emails, a paid candidate is told they can ask their professor (and the email).
        from app.services import course_questions

        line = course_questions.professor_line(db, candidate)
        context["professor_contact"] = line
        if line and line not in (closing or "") and "{professor_contact}" not in (closing or "") + (template.body or ""):
            closing = f"{closing}\n\n{line}".strip() if closing else line
    return build(
        db, context=context, closing=closing, style=template.style,
        rows=rows if show_details else None,
        topics=topics if show_details and spec.topics else None,
        # `picture`: what this one email shows under its text (a QR code), `extra_files` what it carries (a certificate).
        image=picture or find_image(db, template.image_id), image_position="bottom" if picture is not None else template.image_position,
        attachments=email_files.load(db, template.attachment_ids) + list(extra_files or []),
        browser=browser, signed=spec.signed, design=template.design, stars=stars, **fields,
    )


def send(db: Session, key: str, *, registration: Registration | None = None,
         candidate: Candidate | None = None, values: dict | None = None,
         overrides: dict | None = None, manual: bool = False, first: str | None = None,
         picture=None, extra_files=None) -> CandidateEmail | None:
    """Send an automatic email and record it in the candidate's discussions.

    Returns the stored message (its status says whether it was delivered), or
    None when nothing was sent: the email is switched off and nobody asked for
    it (`manual=False`), or it cannot be written yet. `first` tries a way first ("whatsapp") when the template
    leaves the way to the system.
    """
    template = get(db, key)
    if not manual and not template.sends_itself:
        logger.info("The automatic email %r is switched off; nothing was sent.", key)
        return None
    candidate = candidate or (registration.candidate if registration else None)
    if candidate is None:
        return None
    rendered = render_auto(
        db, key, candidate=candidate, registration=registration, values=values,
        template=template, overrides=overrides, picture=picture, extra_files=extra_files,
    )
    if rendered is None:
        return None
    from app.services import letters

    if letters.should_hold(db, key, candidate, manual):
        # Enough automatic messages this week: what can wait goes into the weekly letter.
        return letters.hold(db, candidate, registration, key, rendered, values)
    from app.services import channels, whatsapp, whatsapp_inbox     # here: WhatsApp is not needed to write an email

    channel = template.channel
    if channel in ("auto", "whatsapp"):
        # The way chosen above the inbox (or WhatsApp first), and the next one when it does not work.
        message = channels.deliver(db, candidate, {**rendered, "short": whatsapp_text(rendered)}, kind=key, registration=registration,
                                   first="whatsapp" if channel == "whatsapp" else first)
        if channel == "auto" and message is not None and message.channel == "email" and delivered(message):
            whatsapp.after_email(db, candidate, key, rendered["text"])    # the reminders also on WhatsApp, once a Business number is connected
        return message
    has_phone = whatsapp.normalise(candidate.phone) is not None
    message = None
    if channel in ("email", "both") or not has_phone:
        # WhatsApp only, for someone without a usable number: the email still goes, so nobody is left out.
        message = email_threads.deliver(
            db, candidate, rendered["subject"], rendered["text"], rendered["html"],
            kind=key, author="system", registration=registration,
            files=rendered["files"], inline=rendered["inline"],
        )
    if channel in ("both", "whatsapp") and has_phone:
        texted = whatsapp_inbox.send(db, candidate, whatsapp_text(rendered), kind=key, registration=registration)
        message = message or texted
    elif channel == "email" and delivered(message):
        whatsapp.after_email(db, candidate, key, rendered["text"])    # also on WhatsApp by itself, once a Business number is connected
    return message


def whatsapp_text(rendered: dict) -> str:
    """An automatic email as a WhatsApp message: its title in bold, its text, its button as a link; no signature."""
    lines = [f"*{rendered.get('title')}*"] if rendered.get("title") else []
    text = (rendered.get("text") or "").strip()
    signature = (rendered.get("signature") or "").strip()
    if signature and text.endswith(signature):
        text = text[: -len(signature)].rstrip()
    lines.append(text)
    return "\n\n".join(line for line in lines if line)


def delivered(message: CandidateEmail | None) -> bool:
    """Sent, or kept for the weekly letter (it goes with it)."""
    return bool(message is not None and message.status in ("sent", "in_letter"))


def send_test(to_email: str, rendered: dict) -> str | None:
    """Send a rendered email to the admin's own address. Returns the error, if any."""
    parts, unreadable = email_files.as_mime(rendered["files"], rendered["inline"])
    if unreadable:
        return f"The attached file “{unreadable}” could not be read."
    try:
        send_email(
            to_email=to_email, subject=f"[Test] {rendered['subject']}", body=rendered["html"], is_html=True,
            text_body=rendered["text"], journal=False, attachments=parts or None,
        )
    except (EmailConfigurationError, EmailDeliveryError, ValueError) as exc:
        return str(exc)
    return None
