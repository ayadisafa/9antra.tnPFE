"""What a professor sees about the candidates of their classes: the admin chooses, part by part.

A professor opens "My candidates" (/teacher/candidates) and each candidate's file (/teacher/candidates/{id}): only the
candidates of their own classes, and of a class where they replace a colleague. What the file shows is the parts the
admin opened (Professors › What they see):

  level       their level check: the level found, topic by topic, the check questions
  weekly      the weekly questions: the score each week and what they missed (also each one's line on the course page)
  presence    present, late or absent in the sessions
  feelings    how the weeks went for them: what they said with their weekly answers
  engagement  the engagement score out of 100 and what it comes from (also on the presence sheet)
  background  their studies and their city
  contact     their email and phone
  payment     only whether they are up to date with paying, never an amount
  notes       the admin's notes about them

The admin sets the parts for every professor (system_settings.professor_sees; nothing saved = DEFAULT), and can give one
professor their own choice (professors.sees; empty = like every professor). The admin, and someone given the
Candidates part, see everything (None below). Yasmine tells a professor only what they may see.
"""
from __future__ import annotations

import json

from sqlalchemy.orm import Session

PARTS = (
    {"key": "level", "name": "Level check results", "icon": "bi-signpost-split",
     "about": "Their level before the start, topic by topic, and the check questions."},
    {"key": "weekly", "name": "Weekly questions results", "icon": "bi-patch-check",
     "about": "Their score each week and what they missed."},
    {"key": "presence", "name": "Presence", "icon": "bi-person-check", "about": "Present, late or absent in the sessions."},
    {"key": "feelings", "name": "How the weeks went for them", "icon": "bi-emoji-smile",
     "about": "What they said with their weekly answers."},
    {"key": "engagement", "name": "Engagement score", "icon": "bi-activity", "about": "The score out of 100 and what it comes from."},
    {"key": "background", "name": "Studies and city", "icon": "bi-mortarboard", "about": "Their university and their city."},
    {"key": "contact", "name": "Email and phone", "icon": "bi-telephone", "about": "To write to them or call them."},
    {"key": "payment", "name": "Payment up to date or not", "icon": "bi-wallet2", "about": "Only up to date or late: never an amount."},
    {"key": "notes", "name": "Your notes about them", "icon": "bi-journal-text", "about": "What you wrote in their file."},
)
KEYS = tuple(part["key"] for part in PARTS)
NAMES = {part["key"]: part["name"] for part in PARTS}
DEFAULT = ("level", "weekly", "presence", "feelings", "engagement", "background")
PRESETS = (
    {"key": "names", "name": "Names only", "parts": ()},
    {"key": "learning", "name": "Learning results", "parts": ("level", "weekly", "presence", "feelings")},
    {"key": "profile", "name": "Learning and profile", "parts": DEFAULT},
    {"key": "all", "name": "Everything", "parts": KEYS},
)


def _read(raw) -> tuple[str, ...] | None:
    """The parts kept in a column: None when nothing is saved."""
    if raw is None or raw == "":
        return None
    try:
        values = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(values, list):
        return None
    return tuple(key for key in KEYS if key in values)


def clean(parts) -> tuple[str, ...]:
    """The parts a form sent, in their order, the unknown ones left out."""
    chosen = set(parts or [])
    return tuple(key for key in KEYS if key in chosen)


def for_everyone(db: Session) -> tuple[str, ...]:
    from app.services.settings_service import get_settings

    found = _read(getattr(get_settings(db), "professor_sees", None))
    return DEFAULT if found is None else found


def own_of(professor) -> tuple[str, ...] | None:
    """Their own choice, or None when they see what every professor sees."""
    return _read(getattr(professor, "sees", None))


def of(db: Session, professor) -> tuple[str, ...]:
    own = own_of(professor)
    return own if own is not None else for_everyone(db)


def for_user(db: Session, user) -> tuple[str, ...] | None:
    """What this person sees about a candidate on a professor's pages: None = everything (the admin, or someone given the
    Candidates part); else the parts opened to their professor."""
    from app.models import Professor

    if user is None or getattr(user, "is_admin", False):
        return None
    permissions = getattr(user, "permissions", None)
    if permissions and permissions.get("candidates") in ("view", "edit"):
        return None
    professor_id = getattr(user, "professor_id", None)
    professor = db.get(Professor, professor_id) if professor_id else None
    if professor is None:
        return None if not getattr(user, "is_professor", False) else ()
    return of(db, professor)


def on_class_pages(db: Session, user) -> dict:
    """For a class's course page and presence sheet: what this person sees of a candidate, and where a candidate's name
    leads (a professor to the candidate's file in their space, the admin to the whole file, else nowhere)."""
    sees = for_user(db, user)
    if sees is not None and getattr(user, "professor_id", None):
        link = "/teacher/candidates/"
    elif user is not None and (getattr(user, "is_admin", False)
                               or (getattr(user, "permissions", None) or {}).get("candidates") in ("view", "edit")):
        link = "/candidate/"
    else:
        link = None
    return {"sees": sees, "candidate_link": link}


def set_for_everyone(db: Session, parts) -> tuple[str, ...]:
    from app.services.settings_service import get_settings

    chosen = clean(parts)
    get_settings(db).professor_sees = json.dumps(list(chosen))
    db.commit()
    return chosen


def set_own(db: Session, professor, parts) -> tuple[str, ...] | None:
    """Their own choice (parts), or back to what every professor sees (None)."""
    if parts is None:
        professor.sees = None
        db.commit()
        return None
    chosen = clean(parts)
    professor.sees = json.dumps(list(chosen))
    db.commit()
    return chosen


def preset_of(parts) -> dict | None:
    chosen = set(parts)
    return next((preset for preset in PRESETS if set(preset["parts"]) == chosen), None)


def label(parts) -> str:
    """"Learning results", or "4 of 9 parts" when no preset says it."""
    from app.services.ui_words import t as _t

    preset = preset_of(parts)
    if preset is not None:
        return _t(preset["name"])
    return _t("{0} of {1} parts", len(parts), len(KEYS))


def board(db: Session) -> dict:
    """For the admin (Professors › What they see): the parts for every professor, then each professor's."""
    from app.models import Professor

    everyone = for_everyone(db)
    rows = []
    for professor in db.query(Professor).order_by(Professor.name).all():
        own = own_of(professor)
        sees = own if own is not None else everyone
        rows.append({"professor": professor, "own": own is not None, "sees": sees, "label": label(sees)})
    return {"parts": PARTS, "presets": PRESETS, "everyone": everyone, "everyone_label": label(everyone), "rows": rows,
            "preset": (preset_of(everyone) or {}).get("key")}


# ----------------------------------------------------------------------
# The professor's side: their candidates, and one candidate's file
# ----------------------------------------------------------------------

def _classes(db: Session, professor_id: str) -> list:
    """Their classes, then the classes where they replace a colleague, the running ones first."""
    from app.models import ClassGroup, ClassStatus
    from app.models.classsession import ClassSession

    own = db.query(ClassGroup).filter(ClassGroup.professor_id == professor_id).all()
    replaced_ids = {row[0] for row in db.query(ClassSession.class_group_id).filter(ClassSession.substitute_professor_id == professor_id).all()}
    replaced = [group for group in db.query(ClassGroup).filter(ClassGroup.id.in_(replaced_ids or [""])).all()
                if group.professor_id != professor_id]
    order = {ClassStatus.ONGOING: 0, ClassStatus.NOT_STARTED: 1, ClassStatus.COMPLETED: 2}
    return sorted(own, key=lambda group: (order.get(group.status, 3), group.name or "")) + sorted(replaced, key=lambda group: group.name or "")


def registrations_of(db: Session, professor_id: str, candidate_id: str) -> list:
    """The candidate's places in this professor's classes (none: not their candidate)."""
    from app.models.registration import Registration, RegistrationStatus

    ids = [group.id for group in _classes(db, professor_id)]
    if not ids:
        return []
    return (db.query(Registration).filter(Registration.candidate_id == candidate_id, Registration.class_group_id.in_(ids),
                                          Registration.status != RegistrationStatus.CANCELLED).all())


def _level_result(db: Session, registration):
    from app.services import level_check

    quiz = level_check.current(db, registration.id)
    return quiz, (level_check.result_of(quiz) if quiz is not None else None)


def my_candidates(db: Session, professor_id: str, sees: tuple[str, ...] | None) -> list[dict]:
    """[{"class", "replacing", "rows": [{"registration", "candidate", "name", "level", "weekly", "presence", "engagement"}]}]:
    only the figures they may see."""
    from app.services import attendance, behaviour, weekly_questions
    from app.services.enrollment_service import class_members

    may = (lambda part: True) if sees is None else (lambda part: part in sees)      # noqa: E731
    found = []
    for group in _classes(db, professor_id):
        members = class_members(db, group.id)
        rates = {item["registration"].id: item for item in attendance.class_summary(db, group)["people"]} if may("presence") else {}
        scores = behaviour.scores(db, [registration.candidate for registration in members]) if may("engagement") else {}
        rows = []
        for registration in members:
            candidate = registration.candidate
            if candidate is None:
                continue
            row = {"registration": registration, "candidate": candidate, "name": candidate.full_name or candidate.email}
            if may("level"):
                row["level"] = _level_result(db, registration)[1]
            if may("weekly"):
                learning = weekly_questions.candidate_weeks(db, candidate.id)
                weeks = [week for week in learning.get("weeks", []) if week.get("class_id") == group.id and week.get("done")]
                row["weekly"] = ({"average": round(sum(week["score"] for week in weeks) / len(weeks)), "weeks": len(weeks),
                                  "level": weekly_questions.level_of(sum(week["score"] for week in weeks) / len(weeks))} if weeks else None)
            if may("presence"):
                row["presence"] = rates.get(registration.id)
            if may("engagement"):
                row["engagement"] = scores.get(candidate.id)
            rows.append(row)
        rows.sort(key=lambda row: row["name"].lower())
        found.append({"class": group, "replacing": group.professor_id != professor_id, "rows": rows})
    return found


def candidate_file(db: Session, professor_id: str, candidate, sees: tuple[str, ...] | None) -> dict:
    """One candidate, as the professor may see them: {"name", "classes", "parts": {part: what it shows}, "hidden": [names]}."""
    from app.models.registration import PaymentStatus
    from app.services import attendance, behaviour, level_check, monthly, week_insights, weekly_questions, whatsapp

    may = (lambda part: True) if sees is None else (lambda part: part in sees)      # noqa: E731
    registrations = registrations_of(db, professor_id, candidate.id)
    class_ids = {registration.class_group_id for registration in registrations}
    parts: dict = {}
    if may("level"):
        checks = []
        for registration in registrations:
            quiz, result = _level_result(db, registration)
            if quiz is not None:
                checks.append({"program": level_check.program_name_of(registration), "quiz": quiz, "result": result,
                               "state": level_check.state_of(quiz), "detail": level_check.answers_of(quiz) if result else None})
        parts["level"] = checks
    if may("weekly"):
        learning = weekly_questions.candidate_weeks(db, candidate.id)
        weeks = [week for week in learning.get("weeks", []) if week.get("class_id") in class_ids]
        done = [week for week in weeks if week.get("done")]
        average = round(sum(week["score"] for week in done) / len(done), 1) if done else None
        parts["weekly"] = {"weeks": weeks, "average": average, "level": weekly_questions.level_of(average) if average is not None else None}
    if may("presence"):
        summary = attendance.candidate_summary(db, candidate.id)
        parts["presence"] = summary
    if may("feelings"):
        feelings = week_insights.candidate_feelings(db, candidate.id)
        weeks = [week for week in feelings.get("weeks", []) if getattr(week.get("quiz"), "class_group_id", None) in class_ids]
        parts["feelings"] = dict(feelings, weeks=weeks)
    if may("engagement"):
        parts["engagement"] = behaviour.profile(db, candidate)
    if may("background"):
        parts["background"] = {"university": candidate.university, "city": candidate.city}
    if may("contact"):
        parts["contact"] = {"email": candidate.email, "phone": whatsapp.pretty(candidate.phone) if candidate.phone else None,
                            "whatsapp": whatsapp.link(candidate.phone) if candidate.phone else None}
    if may("payment"):
        # Up to date or not, month by month (services/monthly.py): never how much.
        parts["payment"] = [{"class": registration.class_group,
                             "up_to_date": monthly.state_of(registration) not in ("paused", "owed")
                             and registration.payment_status in (PaymentStatus.PAID, PaymentStatus.PARTIAL)}
                            for registration in registrations]
    if may("notes"):
        parts["notes"] = (candidate.admin_notes or "").strip()
    hidden = [part["name"] for part in PARTS if not may(part["key"])]
    return {"candidate": candidate, "name": candidate.full_name or candidate.email, "registrations": registrations,
            "classes": [registration.class_group for registration in registrations if registration.class_group is not None],
            "parts": parts, "hidden": hidden, "sees": sees}
