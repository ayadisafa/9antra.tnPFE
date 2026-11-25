"""Somebody who is not a candidate yet writes to ask for a place in a program.

Emails from strangers are never answered by themselves (newsletters, spam).
But when one says it wants to register and names a program taught here, the
admin is told, with one button that adds the person and registers them. The
wish and the program are recognised by their words; no language model decides.
"""
from __future__ import annotations

import re
import unicodedata

from sqlalchemy.orm import Session

from app.models.candidate import Candidate
from app.models.notification import Notification
from app.models.program import Program
from app.models.registration import PaymentStatus, Registration, RegistrationStatus

CATEGORY = "REGISTRATION_REQUEST"
# French, English and Tunisian written in Latin letters.
_WISH = re.compile(
    r"inscri\w*|m inscrire|register\w*|registration|enrol+\w*|sign up|rejoindre|participer|integrer|"
    r"nsajel|nsajjel|n7eb n9ra|nheb na9ra|n7eb nsajel|postuler|candidature|je veux suivre|je souhaite suivre|"
    r"i want to (join|follow|take)|i would like to (join|follow|take)|place disponible|comment s inscrire"
)
_WISH_ARABIC = re.compile(r"تسجيل|نسجل|التسجيل|نحب نقرا|أريد التسجيل")


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9+#]+", " ", folded).split())


def wants_to_register(subject: str, body: str) -> bool:
    text = f"{subject or ''} {body or ''}"
    return _WISH.search(_plain(text)) is not None or _WISH_ARABIC.search(text) is not None


def program_named(db: Session, subject: str, body: str) -> Program | None:
    from app.services.chatbot import _program_in       # the same reading of a program's name as the assistant

    return _program_in(db, _plain(f"{subject or ''} {body or ''}"))


def name_from(address: str) -> str:
    """A first guess of the person's name from their address; the admin corrects it on their page."""
    local = re.sub(r"\d+", " ", (address or "").split("@")[0])
    words = [word for word in re.split(r"[._\-+\s]+", local) if len(word) > 1]
    return " ".join(word.capitalize() for word in words)[:80] or (address or "").split("@")[0]


def notice(db: Session, *, sender: str, subject: str, body: str, message_id: str | None = None,
           automatic: bool = False) -> Notification | None:
    """Tell the admin about a stranger's wish to register. None when the email is not one."""
    address = (sender or "").strip().lower()
    if automatic or "@" not in address or re.search(r"no-?reply|newsletter|mailer-daemon|notification", address):
        return None
    if not wants_to_register(subject, body):
        return None
    program = program_named(db, subject, body)
    if program is None:
        return None
    waiting = db.query(Notification).filter(Notification.category == CATEGORY, Notification.is_read.is_(False)).all()
    if any((row.payload or {}).get("email") == address and (row.payload or {}).get("program_id") == program.id for row in waiting):
        return None
    words = " ".join((body or "").split())
    row = Notification(
        recipient_role="admin", category=CATEGORY, title=f"Asks to register: {program.name}",
        message=f"{address} is not a candidate yet and writes: “{words[:220]}{'…' if len(words) > 220 else ''}”",
        action_url="/candidate/all", program_id=program.id,
        payload={"email": address, "name": name_from(address), "program_id": program.id, "program_name": program.name,
                 "subject": (subject or "")[:200], "body": words[:2000], "message_id": message_id},
    )
    db.add(row)
    db.commit()
    return row


def notice_by_phone(db: Session, *, phone: str, text: str, name: str = "", channel: str = "whatsapp") -> Notification | None:
    """The same request when it comes on WhatsApp or by SMS: told to the admin with their number (an email is needed to
    add them: the button opens the form to add a candidate, filled with their name, number and program). None when the
    message is not a wish to register in a program named."""
    from app.services import whatsapp

    number = whatsapp.normalise(phone if str(phone).startswith("+") else "+" + str(phone).lstrip("+")) or whatsapp.normalise(phone)
    if number is None or not wants_to_register("", text):
        return None
    program = program_named(db, "", text)
    if program is None:
        return None
    waiting = db.query(Notification).filter(Notification.category == CATEGORY, Notification.is_read.is_(False)).all()
    if any((row.payload or {}).get("phone") == number and (row.payload or {}).get("program_id") == program.id for row in waiting):
        return None
    words = " ".join((text or "").split())
    who = f"{name} ({number})" if name else number
    row = Notification(
        recipient_role="admin", category=CATEGORY, title=f"Asks to register: {program.name}",
        message=f"{who} is not a candidate yet and writes: “{words[:220]}{'…' if len(words) > 220 else ''}”",
        action_url=whatsapp.link(number) if channel == "whatsapp" else "/candidate/all", program_id=program.id,
        payload={"phone": number, "name": name or "", "program_id": program.id, "program_name": program.name, "channel": channel,
                 "body": words[:2000]},
    )
    db.add(row)
    db.flush()
    return row


def accept(db: Session, notification: Notification) -> tuple[Candidate | None, Registration | None, str | None]:
    """Add the person and register them to the program they asked for. (candidate, registration, problem)."""
    payload = notification.payload if isinstance(notification.payload, dict) else {}
    address, program = (payload.get("email") or "").strip().lower(), db.get(Program, payload.get("program_id") or "")
    if notification.category != CATEGORY or "@" not in address:
        return None, None, "This notification is not a request to register."
    if program is None:
        return None, None, "The program they asked for no longer exists."
    candidate = db.query(Candidate).filter(Candidate.email.ilike(address)).first()
    if candidate is None:
        candidate = Candidate(full_name=payload.get("name") or name_from(address), email=address)
        db.add(candidate)
        db.flush()
    registration = db.query(Registration).filter(
        Registration.candidate_id == candidate.id, Registration.program_id == program.id,
        Registration.status != RegistrationStatus.CANCELLED).first()
    if registration is None:
        price = program.price_online or 0
        registration = Registration(
            candidate_id=candidate.id, program_id=program.id, program_name=program.name, delivery_mode="online",
            total_price=price, total_amount=price, status=RegistrationStatus.PENDING, payment_status=PaymentStatus.UNPAID,
        )
        db.add(registration)
    notification.is_read, notification.status = True, "read"
    db.commit()
    return candidate, registration, None


def fix(db: Session, notification: Notification) -> dict | None:
    """The button of the notification, while the person is not registered to that program yet."""
    payload = notification.payload if isinstance(notification.payload, dict) else {}
    address, program = (payload.get("email") or "").lower(), db.get(Program, payload.get("program_id") or "")
    if not address and payload.get("phone") and program is not None:
        # Written on WhatsApp or by SMS: an email is needed to add them, so the form opens filled in.
        from urllib.parse import urlencode

        from app.services import whatsapp_inbox

        if whatsapp_inbox.find_candidate(db, payload["phone"]) is not None:
            return None
        return {"label": f"Add them in {program.name}", "url": "/candidate/all?" + urlencode(
                    {"add": "1", "name": payload.get("name") or "", "phone": payload["phone"], "program": program.id}),
                "method": "get", "fields": {}, "confirm": None}
    if not address or program is None:
        return None
    candidate = db.query(Candidate).filter(Candidate.email.ilike(address)).first()
    if candidate is not None and db.query(Registration.id).filter(
            Registration.candidate_id == candidate.id, Registration.program_id == program.id,
            Registration.status != RegistrationStatus.CANCELLED).first() is not None:
        return None
    return {
        "label": f"Register them in {program.name}", "url": f"/candidate/requests/{notification.id}/accept", "method": "post", "fields": {},
        "confirm": f"Add {address} as a candidate and register them in {program.name} (online, not paid)? "
                   "They then get the usual payment reminder a day later. You can correct their name on their page.",
    }

# ------------------------------------------------------------------
# Somebody who is a candidate already, and asks for another program
# ------------------------------------------------------------------

# A first-person wish to take a program (stricter than _WISH: “merci pour l'inscription” is not one).
_ASK_PLACE = re.compile(
    r"\b(je|j)\b.{0,15}\b(veux|voudrais|souhaite|souhaiterais|aimerais|desire|compte|suis interesse)\b.{0,25}"
    r"\b(m inscrire|inscrire|inscription|suivre|rejoindre|participer|integrer|commencer)\b"
    r"|\b(inscrivez moi|inscris moi|m inscrire aussi|m inscrire a|m inscrire en|m inscrire au|m inscrire dans|m inscrire pour)\b"
    r"|\bi\b.{0,12}\b(want|would like|wish|d like|am interested)\b.{0,20}\b(to )?(register|sign ?up|enrol+|join|take|follow|start|in)\b"
    r"|\b(please )?(register|enrol+|sign) me\b"
    r"|\b(n7eb|nheb|nhib|n7ib|bghit|nhebb|n7ebb)\b.{0,15}\b(nsaj+el|nsaj+l|nod5ol|nodkhol|na9ra|n9ra|nebda|nqra)\b"
    r"|\b(saj+elni|sajlni)\b"
)
_ASK_PLACE_ARABIC = re.compile(r"(أريد|اريد|أرغب|ارغب|نحب|نحبّ|أود|اود).{0,20}(التسجيل|أسجل|اسجل|نسجل|الانضمام|المشاركة|أدرس|ادرس|نقرا)|سجلني|سجّلني")
_STRONG = re.compile(r"\b(inscri\w*|m inscrire|register\w*|registration|enrol+\w*|sign ?up|sign me|nsaj+el\w*|saj+elni|tasjil)\b")
_LEAVING = re.compile(r"\b(annul\w*|cancel\w*|rembours\w*|refund\w*|desinscri\w*|unsubscribe\w*|arreter|stop)\b")
_QUOTED = re.compile(r"^(>|On .{4,80} wrote:|Le .{4,80} a écrit\s?:|-----Original Message|De\s?:|From:)", re.I | re.M)

_SAY = {
    "fr": {
        "new": "Bien reçu : votre demande d'inscription à « {program} » est transmise à l'équipe, qui l'enregistre et vous envoie la suite : le paiement du premier mois, puis votre classe et sa date de début.",
        "price": "Son prix : {price}.", "both": "{online} DT par mois en ligne, {onsite} DT par mois sur place", "one": "{price} DT par mois",
        "after": "Comme vous suivez déjà « {current} », « {program} » commencera dans une classe qui démarre environ {days} jours après la fin de celle-ci (une formation à la fois).",
        "already": "Vous êtes déjà inscrit(e) à « {program} ».",
        "in_class": "Vous êtes dans la classe {name}, qui commence le {date}.", "running": "Vous êtes dans la classe {name}, en cours.",
        "owes": "Il reste {left} DT à régler ; dès le paiement, vous êtes placé(e) dans une classe.",
        "waiting": "Votre paiement est reçu : votre place dans une classe est en train d'être trouvée.",
    },
    "en": {
        "new": "Well received: your request to register in “{program}” is passed on to the team, who records it and sends you what follows: the payment of the first month, then your class and its start date.",
        "price": "Its price: {price}.", "both": "{online} DT a month online, {onsite} DT a month on site", "one": "{price} DT a month",
        "after": "As you already follow “{current}”, “{program}” will start in a class that begins about {days} days after it ends (one program at a time).",
        "already": "You are already registered in “{program}”.",
        "in_class": "You are in the class {name}, which starts on {date}.", "running": "You are in the class {name}, running now.",
        "owes": "{left} DT is still to pay; once paid, you are placed in a class.",
        "waiting": "Your payment is received: your place in a class is being found.",
    },
    "ar": {
        "new": "وصلنا طلبك: طلب التسجيل في «{program}» أُحيل إلى الفريق، الذي يسجّله ويرسل لك الخطوات التالية: دفع الشهر الأول، ثم قسمك وموعد بدايته.",
        "price": "سعره: {price}.", "both": "{online} دينار في الشهر عن بعد، {onsite} دينار في الشهر حضوريا", "one": "{price} دينار في الشهر",
        "after": "بما أنك تتابع «{current}»، سيبدأ «{program}» في قسم ينطلق بعد حوالي {days} أيام من نهايته (تكوين واحد في كل مرة).",
        "already": "أنت مسجّل مسبقا في «{program}».",
        "in_class": "أنت في القسم {name}، الذي يبدأ يوم {date}.", "running": "أنت في القسم {name}، الجاري حاليا.",
        "owes": "بقي عليك {left} دينار؛ بمجرد الدفع توضع في قسم.",
        "waiting": "وصل دفعك: يجري إيجاد مكان لك في قسم.",
    },
    "tn": {
        "new": "Wselna: talab el inscription mte3ek fi « {program} » t3adda lel équipe, tsajjlou w tab3athlek elli ba3d: khlas awel chhar, ba3d el classe mte3ek w wa9tech tebda.",
        "price": "Soumha: {price}.", "both": "{online} DT fel chhar en ligne, {onsite} DT fel chhar sur place", "one": "{price} DT fel chhar",
        "after": "5ater 9a3ed tetba3 « {current} », « {program} » tebda fi classe tebda 9rib {days} ayem ba3d ma tekmel (formation wa7da fi wa9t wa7ed).",
        "already": "Enti deja msajjel fi « {program} ».",
        "in_class": "Enti fi classe {name}, tebda nhar {date}.", "running": "Enti fi classe {name}, 9a3da temchi.",
        "owes": "Ba9ilek {left} DT; ki tkhalles t7ottek fi classe.",
        "waiting": "El khlas mte3ek wsel: 9a3din nlawjoulek 3la blasa fi classe.",
    },
}


def own_words(body: str) -> str:
    """Their own words: what they wrote above the quoted message they answer."""
    found = _QUOTED.search(body or "")
    return (body or "")[:found.start()] if found else (body or "")


def asks_for_a_place(subject: str, body: str) -> bool:
    text = f"{subject or ''} {own_words(body)}"
    plain = _plain(text)
    if _LEAVING.search(plain):
        return False
    return _ASK_PLACE.search(plain) is not None or _ASK_PLACE_ARABIC.search(text) is not None


def _money(value) -> str:
    return f"{float(value or 0):,.0f}".replace(",", " ")


def from_candidate(db: Session, candidate: Candidate, subject: str, body: str, *, message_id: str | None = None,
                   language: str = "fr") -> dict | None:
    """A candidate writes that they want to register in a program (named). {"text", "note", "state": "new" | "already",
    "program"}; None when the message is not that. A new one becomes the admin's request (one tap registers them)."""
    from app.models.classgroup import ClassStatus
    from app.services.enrollment_service import gap_days
    from app.services.schedule_utils import class_start_dt, format_date_en, format_date_fr
    from app.services.settings_service import get_settings

    if candidate is None or not asks_for_a_place(subject, body):
        return None
    program = program_named(db, subject, own_words(body))
    if program is None:
        return None
    say = _SAY[language if language in _SAY else "fr"]
    who = candidate.full_name or candidate.email
    mine = [item for item in candidate.registrations if item.program_id == program.id
            and item.status not in (RegistrationStatus.CANCELLED, RegistrationStatus.COMPLETED)]
    if mine:
        if not _STRONG.search(_plain(f"{subject or ''} {own_words(body)}")) and not _ASK_PLACE_ARABIC.search(own_words(body)):
            return None                  # “je voudrais suivre la séance de Python”: about their own program, not a new place
        registration = mine[0]
        lines = [say["already"].format(program=program.name)]
        group = registration.class_group
        if group is not None and group.status == ClassStatus.ONGOING:
            lines.append(say["running"].format(name=group.name))
        elif group is not None and group.status == ClassStatus.NOT_STARTED:
            start = class_start_dt(group)
            date = format_date_en(start) if language == "en" else format_date_fr(start) if language == "fr" else (f"{start:%d/%m/%Y}" if start else "?")
            lines.append(say["in_class"].format(name=group.name, date=date))
        elif (registration.remaining_amount or 0) > 0.01:
            lines.append(say["owes"].format(left=_money(registration.remaining_amount)))
        else:
            lines.append(say["waiting"])
        return {"state": "already", "program": program, "text": " ".join(lines),
                "note": f"{who} asks to register in {program.name}, but is already registered in it: told where they are."}
    lines = [say["new"].format(program=program.name)]
    if program.price_online and program.price_onsite:
        lines.append(say["price"].format(price=say["both"].format(online=_money(program.price_online), onsite=_money(program.price_onsite))))
    elif program.price_online or program.price_onsite:
        lines.append(say["price"].format(price=say["one"].format(price=_money(program.price_online or program.price_onsite))))
    following = [item for item in candidate.registrations if item.status == RegistrationStatus.ASSIGNED and item.class_group is not None
                 and item.class_group.status != ClassStatus.COMPLETED]
    if following:
        lines.append(say["after"].format(current=following[0].program_name or following[0].class_group.name, program=program.name,
                                         days=gap_days(get_settings(db))))
    address = (candidate.email or "").strip().lower()
    waiting = db.query(Notification).filter(Notification.category == CATEGORY, Notification.is_read.is_(False)).all()
    if not any((row.payload or {}).get("email") == address and (row.payload or {}).get("program_id") == program.id for row in waiting):
        words = " ".join(own_words(body).split())
        db.add(Notification(
            recipient_role="admin", category=CATEGORY, title=f"Asks to register: {program.name}",
            message=f"{who} (already a candidate) writes: “{words[:220]}{'…' if len(words) > 220 else ''}”",
            action_url=f"/candidate/{candidate.id}", program_id=program.id, candidate_id=candidate.id,
            payload={"email": address, "name": candidate.full_name or name_from(address), "program_id": program.id, "program_name": program.name,
                     "subject": (subject or "")[:200], "body": words[:2000], "message_id": message_id, "candidate_id": candidate.id},
        ))
        db.commit()
    return {"state": "new", "program": program, "text": " ".join(lines),
            "note": f"{who} asks to register in {program.name}: it waits for you in the bell (one tap registers them); they were told it is passed on."}
