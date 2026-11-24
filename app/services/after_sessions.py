"""What goes by itself after the sessions, each with its timer on the Reminders page (services/timings.py):

  session_qr     some time after each session, to each candidate who was there: a QR code (and a link) to rate it
  review_qr      some time after the class's last session, to each candidate without a review yet: the QR code of
                 their own review page; their professor gets the class's review link to share
  certificate    some time after the class's last session, once the program is paid in full: the certificate (PDF)
                 with a QR code anyone can scan to check it (services/certificates.py); a candidate who still owes
                 gets it when they pay
  sessions_done  some time after a candidate's last paid session (the end of their month, or of the program) when
                 what comes next is not paid: bravo, what is left to pay, the next sessions waiting; not when they
                 already said they continue or stop

The three QR codes start off: the admin chooses which ones go. Each message goes once (followup_sends, kept before it
is sent), and only for what ended after it was switched on, and less than a week ago (a certificate waits longer for
the payment), so switching one on never sends to the whole past.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

KINDS = ("session_qr", "review_qr", "certificate", "sessions_done")
QR_KINDS = ("session_qr", "review_qr", "certificate")
WINDOW = timedelta(days=7)                  # a moment more than a week past is not sent (like every watching reminder)
CERTIFICATE_WAIT = timedelta(days=120)      # how long a certificate waits for the payment


def _now():
    from app.services.schedule_utils import local_now

    return local_now()


# ------------------------------------------------------------------
# Once each, and only from when it is on
# ------------------------------------------------------------------

def since(db: Session, kind: str) -> datetime | None:
    """From when this kind is on (local time): what ended before is never sent."""
    from app.models.after_session import FollowupSend
    from app.services.schedule_utils import utc_to_local

    row = db.query(FollowupSend).filter(FollowupSend.key == f"since:{kind}").first()
    return utc_to_local(row.at) if row is not None else None


def mark_since(db: Session, kind: str, *, again: bool = False) -> None:
    """It is on from now (`again`: switched on once more, the time it was off does not count)."""
    from app.models.after_session import FollowupSend

    row = db.query(FollowupSend).filter(FollowupSend.key == f"since:{kind}").first()
    if row is None:
        db.add(FollowupSend(key=f"since:{kind}", kind="since", at=datetime.utcnow()))
    elif again:
        row.at = datetime.utcnow()
    db.flush()


def _sent(db: Session, key: str) -> bool:
    from app.models.after_session import FollowupSend

    return db.query(FollowupSend.id).filter(FollowupSend.key == key).first() is not None


def _keep(db: Session, key: str, kind: str, registration_id: str | None = None):
    """Kept before it goes: whatever happens next, it never goes twice."""
    from app.models.after_session import FollowupSend

    row = FollowupSend(key=key, kind=kind, registration_id=registration_id, status="sending")
    db.add(row)
    db.commit()
    return row


def _went(db: Session, row, message) -> bool:
    from app.services import email_templates

    went = email_templates.delivered(message) or (message is not None and message.status == "to_send")
    row.status = "sent" if went else ("off" if message is None else "failed")
    db.commit()
    return went


def _due(db: Session, kind: str, moment: datetime, now: datetime, *, window: timedelta = WINDOW) -> bool:
    """The moment this message follows (a session's end) is past by its timer, after it was switched on, not too long ago."""
    from app.services import timings

    started = since(db, kind)
    return (started is not None and moment >= started and moment + timings.get(db, kind).delta <= now
            and now - moment <= window)


def _base(db: Session) -> str:
    from app.services.settings_service import public_base_url

    return public_base_url(db).rstrip("/")


# ------------------------------------------------------------------
# The rating of each session (QR code after it)
# ------------------------------------------------------------------

def rating_for(db: Session, session, class_group, registration):
    """This candidate's rating of this session (made once, empty until they answer)."""
    from app.models.after_session import SessionRating

    row = (db.query(SessionRating).filter(SessionRating.session_id == session.id, SessionRating.registration_id == registration.id)
           .first())
    if row is None:
        row = SessionRating(token=secrets.token_urlsafe(18), session_id=session.id, class_group_id=class_group.id,
                            registration_id=registration.id, candidate_id=registration.candidate_id)
        db.add(row)
        db.flush()
    return row


def rating_by_token(db: Session, token: str):
    from app.models.after_session import SessionRating

    if not token or len(token) < 16:
        return None
    return db.query(SessionRating).filter(SessionRating.token == token).first()


def save_rating(db: Session, row, stars, words: str = "") -> None:
    try:
        stars = int(stars)
    except (TypeError, ValueError):
        raise ValueError("Choisissez de 1 à 5 étoiles.")
    if not 1 <= stars <= 5:
        raise ValueError("Choisissez de 1 à 5 étoiles.")
    row.stars, row.words, row.answered_at = stars, (words or "").strip()[:1000] or None, datetime.utcnow()
    db.commit()


def _session_qr(db: Session, session, class_group, ended: datetime, now: datetime, *, manual: bool = False) -> int:
    """`manual`: asked from the class's page (sent even when switched off, again at each press)."""
    from app.services import attendance, email_templates, monthly, qr_codes
    from app.services.schedule_utils import format_date_fr

    if not manual and not _due(db, "session_qr", ended, now):
        return 0
    marks = attendance.marks_of(db, session.id)
    done = 0
    for registration in attendance.members(db, class_group.id, on=session.session_date):
        mark = marks.get(registration.id)
        if (mark is not None and mark.status == "absent") or registration.candidate is None or monthly.paused(registration):
            continue                        # only those who were there (or not marked yet), with their access open
        key = f"session_qr:{session.id}:{registration.id}" + (f":{datetime.utcnow():%Y%m%d%H%M%S%f}" if manual else "")
        if _sent(db, key):
            continue
        row = _keep(db, key, "session_qr", registration.id)
        rating = rating_for(db, session, class_group, registration)
        link = f"{_base(db)}/rate/{rating.token}"
        message = email_templates.send(db, "session_qr", registration=registration, manual=manual,
                                       picture=qr_codes.email_picture(db, link, "qr-seance.png"),
                                       values={"rating_link": link, "session_date": format_date_fr(session.session_date),
                                               "session_topic": session.topic or "Séance"})
        done += _went(db, row, message)
    return done


# ------------------------------------------------------------------
# The review QR code after the last session
# ------------------------------------------------------------------

def review_qr(db: Session, class_group, registrations, *, manual: bool = False) -> int:
    """The QR code of each candidate's own review page (those who have not answered), and the class's link to its
    professor. `manual`: asked from the class's page (sent even when switched off, once more)."""
    from app.services import email_templates, program_feedback, qr_codes, team_messages

    done = 0
    for registration in registrations:
        if registration.candidate is None:
            continue
        review = program_feedback.review_row(db, registration, class_group)
        if review.status == "received":
            continue
        key = f"review_qr:{class_group.id}:{registration.id}" + (f":{datetime.utcnow():%Y%m%d%H%M%S}" if manual else "")
        if _sent(db, key):
            continue
        row = _keep(db, key, "review_qr", registration.id)
        link = f"{_base(db)}/opinion/{review.external_id}"
        message = email_templates.send(db, "review_qr", registration=registration, values={"feedback_link": link}, manual=manual,
                                       picture=qr_codes.email_picture(db, link, "qr-avis.png"))
        if _went(db, row, message):
            program_feedback.asked_by_qr(db, review)
            done += 1
    key = f"review_qr:{class_group.id}:professor"
    if class_group.professor_id and (manual or not _sent(db, key)):
        if not _sent(db, key):
            _keep(db, key, "review_qr")
        link = f"{_base(db)}/opinion/class/{program_feedback.class_token(db, class_group)}"
        db.commit()
        team_messages.send(db, f"professor:{class_group.professor_id}",
                           f"La dernière séance de {class_group.name} est terminée. Voici le lien de l'avis de la classe : partagez-le dans "
                           "le groupe de la classe (ou ouvrez-le pour montrer son QR code) ; chacun donne son avis en dix secondes.",
                           ["app", "email", "whatsapp"], author="The assistant", subject=f"L'avis des candidats de {class_group.name}",
                           cta=("Le lien de l'avis", link))
    return done


def _review_qr(db: Session, session, class_group, ended: datetime, now: datetime) -> int:
    from app.services import attendance

    if not _due(db, "review_qr", ended, now):
        return 0
    return review_qr(db, class_group, attendance.members(db, class_group.id, on=session.session_date))


# ------------------------------------------------------------------
# The certificate
# ------------------------------------------------------------------

def may_have_certificate(registration, last_day) -> str | None:
    """Why this candidate gets no certificate yet ("owes", "stopped"), or None when they do."""
    from app.services import monthly

    if monthly.ended_before(registration, last_day):
        return "stopped"                     # they stopped after their months: the program was not completed
    if (registration.remaining_amount or 0) > 0.009:
        return "owes"
    return None


def send_certificate(db: Session, registration, *, manual: bool = False):
    """The certificate of one candidate (made once), sent with its PDF. Returns the message."""
    from app.services import certificates, email_templates

    certificate = certificates.issue(db, registration)
    file = certificates.file_of(db, certificate)
    db.commit()
    return email_templates.send(db, "certificate", registration=registration, manual=manual, extra_files=[file],
                                values={"certificate_link": certificates.link_of(db, certificate), "certificate_code": certificate.code})


def certificate_once(db: Session, registration, *, manual: bool = False):
    """The certificate of one candidate, sent once whoever asks (the pass or the class's page). None when it went already."""
    key = f"certificate:{registration.id}"
    if _sent(db, key):
        return None
    row = _keep(db, key, "certificate", registration.id)
    message = send_certificate(db, registration, manual=manual)
    _went(db, row, message)
    return message


def last_held(db: Session, class_group, now: datetime | None = None):
    """The class's latest session that has already ended (today's once its hours are over), or None."""
    from app.models.classsession import ClassSession
    from app.services import meetings

    now = now or _now()
    for session in (db.query(ClassSession).filter(ClassSession.class_group_id == class_group.id, ClassSession.session_date <= now.date())
                    .order_by(ClassSession.session_date.desc()).limit(3).all()):
        if meetings.hours_of(session, class_group)[1] <= now:
            return session
    return None


def session_qr_now(db: Session, class_group) -> tuple[int, object]:
    """The rating QR code of the class's last session, now (the class's page): (how many went, the session or None)."""
    session = last_held(db, class_group)
    if session is None:
        return 0, None
    now = _now()
    return _session_qr(db, session, class_group, now, now, manual=True), session


def last_session(db: Session, class_group):
    from app.models.classsession import ClassSession

    return (db.query(ClassSession).filter(ClassSession.class_group_id == class_group.id)
            .order_by(ClassSession.session_date.desc()).first())


def class_registrations(db: Session, class_group) -> list:
    from app.models import Registration
    from app.models.registration import RegistrationStatus

    return (db.query(Registration).filter(Registration.class_group_id == class_group.id, Registration.status != RegistrationStatus.CANCELLED)
            .all())


def _certificates(db: Session, now: datetime) -> int:
    from app.models import ClassGroup
    from app.models.classsession import ClassSession
    from app.services import meetings

    done = 0
    recent = {row[0] for row in db.query(ClassSession.class_group_id).filter(ClassSession.session_date >= (now - CERTIFICATE_WAIT).date()).distinct()}
    for class_group in db.query(ClassGroup).filter(ClassGroup.id.in_(recent)).all() if recent else []:
        last = last_session(db, class_group)
        if last is None:
            continue
        ended = meetings.hours_of(last, class_group)[1]
        if not _due(db, "certificate", ended, now, window=CERTIFICATE_WAIT):
            continue
        for registration in class_registrations(db, class_group):
            if registration.candidate is None or may_have_certificate(registration, last.session_date):
                continue                   # still owes: it goes when they pay (the next pass)
            message = certificate_once(db, registration)
            done += bool(message is not None and message.status in ("sent", "to_send", "in_letter"))
    return done


# ------------------------------------------------------------------
# Their paid sessions are done: complete the payment, keep going
# ------------------------------------------------------------------

def paid_period(db: Session, registration) -> dict | None:
    """Where this candidate stands at the end of what they paid: {"case": "month" | "end", "sessions" (theirs, done
    or to do), "next" (the first session of the next month), "number" (that month), "next_start"}; None without a class."""
    from app.models.classsession import ClassSession
    from app.services import monthly

    group = registration.class_group
    if group is None:
        return None
    sessions = (db.query(ClassSession).filter(ClassSession.class_group_id == group.id).order_by(ClassSession.session_date.asc()).all())
    if not sessions:
        return None
    paid, total = monthly.months_paid(registration), monthly.months_of(registration)
    next_start = monthly.month_start(registration, paid + 1) if 1 <= paid < total else None
    if next_start is not None:
        mine = [session for session in sessions if session.session_date < next_start]
        rest = [session for session in sessions if session.session_date >= next_start]
        if mine and rest:
            return {"case": "month", "sessions": mine, "next": rest[0], "number": paid + 1, "next_start": next_start}
    return {"case": "end", "sessions": sessions, "next": None, "number": None, "next_start": None}


def _sessions_done(db: Session, now: datetime) -> int:
    from app.models import Registration
    from app.models.registration import RegistrationStatus
    from app.services import email_templates, meetings, monthly
    from app.services.schedule_utils import format_date_fr

    done = 0
    for registration in (db.query(Registration).filter(Registration.class_group_id.isnot(None), Registration.status != RegistrationStatus.CANCELLED)
                         .all()):
        if registration.candidate is None or monthly.stopped(registration):
            continue
        where = paid_period(db, registration)
        if where is None:
            continue
        last = where["sessions"][-1]
        ended = meetings.hours_of(last, registration.class_group)[1]
        if ended > now or not _due(db, "sessions_done", ended, now):
            continue
        if where["case"] == "month":
            if monthly.answer_for(registration, where["number"]) in ("yes", "no"):
                continue                   # they already said they continue, or stop
            amount = monthly.month_price(registration)
            next_step = (f"Pour continuer avec le mois {where['number']}, qui commence le {format_date_fr(where['next_start'])}, il suffit de le "
                         f"régler : votre prochaine séance est le {format_date_fr(where['next'].session_date)}.")
            link = f"{_base(db)}/month/{monthly.ensure_token(db, registration)}" if monthly.upcoming(registration) else ""
            key = f"sessions_done:{registration.id}:{where['number'] - 1}"
        else:
            amount = float(registration.remaining_amount or 0)
            if amount <= 0.009:
                continue                   # paid in full: nothing to complete
            next_step = ("Une fois le paiement complet, vous recevez votre certificat, avec son QR code."
                         if email_templates.is_on(db, "certificate") else "Une fois le paiement complet, votre formation est entièrement réglée.")
            link = ""
            key = f"sessions_done:{registration.id}:end"
        if _sent(db, key):
            continue
        count = len(where["sessions"])
        row = _keep(db, key, "sessions_done", registration.id)
        message = email_templates.send(db, "sessions_done", registration=registration,
                                       values={"sessions_done": f"{count} séance{'s' if count != 1 else ''}", "amount_due": monthly.money(amount),
                                               "next_step": next_step, "continue_link": link})
        done += _went(db, row, message)
    return done


# ------------------------------------------------------------------
# The pass (every minute, with the other reminders)
# ------------------------------------------------------------------

def tick(db: Session, now: datetime | None = None) -> dict:
    """Everything due after the sessions. Returns how many of each went."""
    from app.models import ClassGroup
    from app.models.classsession import ClassSession
    from app.services import email_templates, meetings, program_feedback

    now = now or _now()
    done = {kind: 0 for kind in KINDS}
    on = {kind: email_templates.is_on(db, kind) for kind in KINDS}
    if not any(on.values()):
        return done
    for kind in KINDS:
        if on[kind] and since(db, kind) is None:
            mark_since(db, kind)           # on from now: what ended before is never sent
    db.commit()
    if on["session_qr"] or on["review_qr"]:
        for session in (db.query(ClassSession).filter(ClassSession.session_date >= (now - WINDOW - timedelta(days=1)).date(),
                                                      ClassSession.session_date <= now.date()).all()):
            class_group = db.get(ClassGroup, session.class_group_id)
            if class_group is None:
                continue
            ended = meetings.hours_of(session, class_group)[1]
            if ended > now:
                continue
            if on["session_qr"]:
                done["session_qr"] += _session_qr(db, session, class_group, ended, now)
            if on["review_qr"] and program_feedback.is_last_session(db, session):
                done["review_qr"] += _review_qr(db, session, class_group, ended, now)
    if on["certificate"]:
        done["certificate"] = _certificates(db, now)
    if on["sessions_done"]:
        done["sessions_done"] = _sessions_done(db, now)
    return done


# ------------------------------------------------------------------
# The class's page, and the suggestions
# ------------------------------------------------------------------

def class_view(db: Session, class_group) -> dict:
    """What the class's page shows: each session's stars and words, the certificates given and waiting."""
    from app.models.after_session import SessionRating
    from app.models.classsession import ClassSession
    from app.services import certificates, email_templates

    rows = db.query(SessionRating).filter(SessionRating.class_group_id == class_group.id).all()
    by_session: dict[str, list] = {}
    for row in rows:
        by_session.setdefault(row.session_id, []).append(row)
    sessions = []
    for session_id, ratings in by_session.items():
        session = db.get(ClassSession, session_id)
        answered = [row for row in ratings if row.stars]
        sessions.append({"session": session, "asked": len(ratings), "answered": len(answered),
                         "stars": round(sum(row.stars for row in answered) / len(answered), 1) if answered else None,
                         "words": [row.words for row in answered if row.words][:3]})
    sessions.sort(key=lambda item: item["session"].session_date if item["session"] else datetime.min.date(), reverse=True)
    last = last_session(db, class_group)
    people = class_registrations(db, class_group)
    given = [person for person in people if certificates.of_registration(db, person.id) is not None]
    waiting = [person for person in people if certificates.of_registration(db, person.id) is None
               and last is not None and may_have_certificate(person, last.session_date) == "owes"]
    held = last_held(db, class_group)
    return {"sessions": sessions[:12], "on": {kind: email_templates.is_on(db, kind) for kind in KINDS},
            "certificates": len(given), "owing": len(waiting), "people": len(people), "held": held}


def suggestions(db: Session) -> list[dict]:
    """Why each one that is off would help now (counted from the records): {"key", "score", "why", "seen"}."""
    from app.models import ClassGroup, ClassStatus
    from app.models.classsession import ClassSession
    from app.models.feedback import CandidateFeedback
    from app.services import email_templates
    from app.services.ui_words import t as _t

    today = _now().date()
    found = []
    ended = db.query(ClassSession).filter(ClassSession.session_date >= today - timedelta(days=30), ClassSession.session_date < today).count()
    if not email_templates.is_on(db, "session_qr"):
        found.append({"key": "session_qr", "score": 14 + min(ended, 20), "seen": bool(ended),
                      "why": _t("{0} sessions ended in the last 30 days: a QR code after each one tells you what worked, while it is fresh.", ended)
                      if ended else _t("Common in training centres: a ten-second rating after each session tells the professor what to keep.")})
    waiting = db.query(CandidateFeedback).filter(CandidateFeedback.status.in_(("to_ask", "asked"))).count()
    if not email_templates.is_on(db, "review_qr"):
        found.append({"key": "review_qr", "score": 12 + min(waiting, 20), "seen": bool(waiting),
                      "why": _t("{0} candidates have not given their review yet: a QR code right after the last session doubles the answers.", waiting)
                      if waiting else _t("Common in training centres: the review asked with a QR code at the end, while it is fresh.")})
    finished = db.query(ClassGroup).filter(ClassGroup.status == ClassStatus.COMPLETED).count()
    if not email_templates.is_on(db, "certificate"):
        found.append({"key": "certificate", "score": 10 + min(finished * 3, 20), "seen": bool(finished),
                      "why": _t("{0} classes are finished: send each candidate their certificate with a QR code anyone can check.", finished)
                      if finished else _t("Common in training centres: a certificate with a QR code that employers can check in one scan.")})
    if not email_templates.is_on(db, "sessions_done"):
        found.append({"key": "sessions_done", "score": 16, "seen": False,
                      "why": _t("Common in training centres: when the sessions paid for are over, a word to complete the payment and keep going.")})
    return found
