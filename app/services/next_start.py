"""When a second program starts: a calendar the candidate opens from the email that says “one program at a time”.

A candidate who pays for a program while they follow another class is placed in a class of it that starts some days
after their current class ends (enrollment_service). When they are in the FIRST month of the program they follow (it
is paid month by month, services/monthly.py), the email also links to a calendar: the months of that program, and for
each one the month the new program would start if they stopped after it. They keep going to the end (the place already
kept), or stop after this month or a later one and start sooner. Their choice is applied by rules, never by a model:
the months of their current program are set (monthly: nothing more is owed after them, the later sessions are not
theirs), and the new registration is placed in a class of its program starting then (an open one, or a new one); the
admin is told. It can be changed until the new class starts or the month after the chosen one begins.

The page needs no sign-in (the link is theirs alone, `Registration.start_token`); a GET only shows the calendar (mail
scanners open every link), the choice is a POST.
"""
from __future__ import annotations

import logging
import secrets
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.models.activity import Activity
from app.models.notification import Notification
from app.models.registration import PaymentStatus, Registration, RegistrationStatus

logger = logging.getLogger(__name__)
NEAR_DAYS = 21                 # an open class starting this many days after the chosen start is taken, else one is added
MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def _today() -> date:
    from app.services.schedule_utils import local_now

    return local_now().date()


def month_label(day: date | None) -> str:
    return f"{MONTHS_FR[day.month - 1]} {day.year}" if day else ""


def day_label(day: date | None) -> str:
    from app.services.schedule_utils import format_date_fr

    return format_date_fr(day) if day else ""


def ensure_token(db: Session, registration: Registration) -> str:
    if not registration.start_token:
        registration.start_token = secrets.token_urlsafe(18)
        db.flush()
    return registration.start_token


def by_token(db: Session, token: str) -> Registration | None:
    if not token or len(token) < 16:
        return None
    return db.query(Registration).filter(Registration.start_token == token).first()


def current_of(db: Session, registration: Registration) -> Registration | None:
    """The candidate's registration whose class is in the way (running or about to start): the program they follow."""
    from app.services.enrollment_service import class_in_the_way

    group = class_in_the_way(db, registration)
    if group is None:
        return None
    return (db.query(Registration).filter(Registration.candidate_id == registration.candidate_id, Registration.id != registration.id,
                                          Registration.class_group_id == group.id, Registration.status == RegistrationStatus.ASSIGNED).first())


def _new_class_start(db: Session, registration: Registration, after: date) -> date:
    """The first session day, in the first week of a month, of a class of the new program starting on or after `after`."""
    from app.services.enrollment_service import default_schedule, first_week_on_or_after
    from app.services.settings_service import get_settings

    days = default_schedule(db, registration.program, get_settings(db))[0]
    return first_week_on_or_after(after, days)


def options(db: Session, registration: Registration) -> list[dict]:
    """For each month of the program they follow, from this one: until when they follow it, and from when the new one
    starts. [{"after": k, "of": n, "until": date, "from": date, "whole": bool, "chosen": bool}] (empty: nothing to choose)."""
    from app.services import monthly
    from app.services.enrollment_service import gap_days
    from app.services.schedule_utils import class_end_dt
    from app.services.settings_service import get_settings

    current = current_of(db, registration)
    if current is None or current.program is None or registration.program is None or monthly.start_of(current) is None:
        return []
    total = monthly.program_months(current.program)
    if total < 2:
        return []
    today = _today()
    first = max(1, monthly.month_now(current, today), monthly.months_paid(current))
    gap = gap_days(get_settings(db))
    ends = class_end_dt(current.class_group)
    chosen = int((registration.start_choice or "0").split(":")[-1] or 0) if (registration.start_choice or "").startswith("after:") else 0
    found = []
    for number in range(first, total + 1):
        whole = number == total
        following = monthly.month_start(current, number + 1)
        if not whole and (following is None or following <= today):
            continue                                     # that month already began: too late to stop before it
        until = (ends.date() if ends else monthly.month_start(current, total + 1)) if whole else following - timedelta(days=1)
        found.append({"after": number, "of": total, "until": until, "from": _new_class_start(db, registration, until + timedelta(days=gap)),
                      "whole": whole, "chosen": chosen == number if chosen else whole})
    return found if len(found) > 1 else []


def offered(db: Session, registration: Registration) -> bool:
    """The calendar is offered in the email when they are in the first month of the program they follow (or before it)."""
    from app.services import monthly

    current = current_of(db, registration)
    return current is not None and monthly.month_now(current, _today()) <= 1 and bool(options(db, registration))


def open_now(db: Session, registration: Registration) -> bool:
    """Whether they can still choose: their new class has not started, and there is a choice."""
    from app.models.classgroup import ClassStatus

    if registration.status == RegistrationStatus.CANCELLED or registration.payment_status != PaymentStatus.PAID:
        return False
    group = registration.class_group
    if group is not None and group.status != ClassStatus.NOT_STARTED:
        return False
    return bool(options(db, registration))


def calendar(db: Session, registration: Registration) -> dict:
    """The months for the page: the program they follow month by month, then where the new one would start."""
    from app.services import monthly

    current = current_of(db, registration)
    rows = options(db, registration)
    if current is None or not rows:
        return {"months": [], "options": []}
    today = _today()
    running = monthly.month_now(current, today)
    months = [{"number": number, "starts": monthly.month_start(current, number), "label": month_label(monthly.month_start(current, number)),
               "now": number == running, "past": number < running} for number in range(1, rows[0]["of"] + 1)]
    for row in rows:
        row.update(until_label=day_label(row["until"]), from_label=day_label(row["from"]), from_month=month_label(row["from"]))
    return {"months": months, "options": rows, "current": current, "running": running}


def link(db: Session, registration: Registration, base_url: str) -> str:
    return f"{(base_url or '').rstrip('/')}/start/{ensure_token(db, registration)}"


def _place_from(db: Session, registration: Registration, start: date):
    """A class of the new program starting on `start` or a little after: an open one with a seat, else a new one."""
    from app.models.classgroup import ClassGroup, ClassStatus
    from app.services.enrollment_service import class_capacity, create_class, enrolled_count
    from app.services.schedule_utils import class_start_dt
    from app.services.settings_service import get_settings

    near = []
    for group in db.query(ClassGroup).filter(ClassGroup.program_id == registration.program_id, ClassGroup.status == ClassStatus.NOT_STARTED).all():
        begins = class_start_dt(group)
        if begins is None or not start <= begins.date() <= start + timedelta(days=NEAR_DAYS):
            continue
        if group.id != registration.class_group_id and enrolled_count(db, group.id) >= class_capacity(group):
            continue
        near.append((begins, group))
    if near:
        return min(near, key=lambda item: item[0])[1], False
    return create_class(db, registration.program, settings=get_settings(db), auto_created=True, rule_date=True, start_date=start), True


def choose(db: Session, registration: Registration, after: int) -> dict | None:
    """They follow their current program until month `after` (the whole program when it is the last), and start the new
    one then. Returns what happened, or None when that choice is not open."""
    from app.services import monthly
    from app.services.enrollment_service import HELD_TITLE, move_registration

    rows = {row["after"]: row for row in options(db, registration)}
    row = rows.get(after)
    current = current_of(db, registration)
    if row is None or current is None or not open_now(db, registration):
        return None
    who = registration.candidate.full_name or registration.candidate.email
    if row["whole"]:
        if current.months and current.months < monthly.program_months(current.program):
            current.months = None                        # back to the whole program
        current.month_answer = None
    else:
        current.months = after
        current.month_answer, current.month_answer_at = f"{after + 1}:no", datetime.utcnow()
    group, created = _place_from(db, registration, row["from"])
    moved_from = registration.class_group
    if registration.class_group_id != group.id:
        move_registration(db, registration.id, group.id)
        db.refresh(registration)
    registration.start_choice, registration.start_chosen_at = f"after:{after}", datetime.utcnow()
    for note in db.query(Notification).filter(Notification.registration_id == registration.id, Notification.category == "ASSIGNMENT_PENDING",
                                              Notification.title == HELD_TITLE).all():
        note.is_read, note.status, note.read_at = True, "settled", datetime.utcnow()
    starts = f"{registration.program_name} starts on {row['from']:%d/%m/%Y} in {group.name}"
    message = (f"{who} keeps {current.program_name} to its end; {starts}." if row["whole"] else
               f"{who} follows {current.program_name} until month {after} of {row['of']} ({row['until']:%d/%m/%Y}); {starts}.")
    if created:
        message += " A class was added for them."
    db.add(Activity(candidate_id=registration.candidate_id, event_type="NEXT_START_CHOSEN", details=f"Chosen on the calendar: {message}"
                    + (f" Before: {moved_from.name}." if moved_from is not None and moved_from.id != group.id else "")))
    db.add(Notification(
        recipient_role="admin", category="NEXT_START_CHOICE", candidate_id=registration.candidate_id, registration_id=registration.id,
        program_id=registration.program_id, title=f"{who} chose when {registration.program_name} starts", message=message[:500],
        action_url=f"/classes/{group.id}?registration={registration.id}"))
    db.commit()
    return {"row": row, "class": group, "created": created, "current": current}


def email_values(db: Session, registration: Registration, base_url: str) -> dict:
    """For the “one program at a time” email: the calendar's link and its sentence, when it is offered."""
    if not offered(db, registration):
        return {"calendar_link": "", "calendar_line": ""}
    current = current_of(db, registration)
    url = link(db, registration, base_url)
    return {"calendar_link": url,
            "calendar_line": (f"Vous êtes dans le premier mois de « {current.program_name} » : vous pouvez aussi choisir sur ce calendrier "
                              f"le mois où commencer « {registration.program_name} », après ce mois-ci ou après un mois suivant si vous "
                              f"continuez : {url}")}
