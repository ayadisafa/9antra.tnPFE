"""A professor takes an open class from their space (My space › My classes › "Open classes you can take").

An open class is a class not finished that waits for a professor. A professor sees the ones they can take: its program
among their specialities, available (their switch and their dates), free at its hours in its weeks, not away on its
first day: the same checks as the automatic pick (enrollment_service.able_to_take). Settings › Classes › "Professors
may take an open class" says how: at once (the admin is told), after the admin's approval (the request waits on
Professors › Who teaches what, with Approve and Refuse), or not at all. Once the class is theirs, its candidates are
told who teaches them and how to write to them.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, String, Text
from sqlalchemy.orm import Session

from app.database import Base
from app.models import ClassGroup, ClassStatus, Professor
from app.models.notification import Notification
from app.services.ui_words import t as _t

logger = logging.getLogger(__name__)

MODES = ("now", "approve", "off")


class ClassTake(Base):
    """A professor asks to take an open class; the admin decides (when the admin approves each one)."""

    __tablename__ = "class_takes"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    professor_id = Column(String, nullable=False, index=True)
    class_group_id = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False, default="requested")   # requested | approved | refused | closed
    decided_by = Column(String, nullable=True)
    decided_at = Column(DateTime, nullable=True)
    decision_note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


def mode(db: Session) -> str:
    """now (taken at once, the admin is told) | approve (the admin approves each one) | off (only the admin gives classes)."""
    from app.services.settings_service import get_settings

    value = getattr(get_settings(db), "professor_take_classes", None) or "now"
    return value if value in MODES else "now"


def is_open(db: Session, group: ClassGroup | None) -> bool:
    """Not finished, with a program, and waiting for a professor (an old class that names its professor is not)."""
    if group is None or group.professor_id is not None or group.status == ClassStatus.COMPLETED or group.program_id is None:
        return False
    name = (group.professor_name or "").strip()
    return not name or db.query(Professor.id).filter(Professor.name == name).first() is None


def may_take(db: Session, professor: Professor, group: ClassGroup) -> bool:
    from app.services.enrollment_service import able_to_take

    return is_open(db, group) and any(item.id == professor.id for item in able_to_take(db, group))


def _asked(db: Session, professor_id: str, class_id: str) -> ClassTake | None:
    return (db.query(ClassTake).filter(ClassTake.professor_id == professor_id, ClassTake.class_group_id == class_id,
                                       ClassTake.status == "requested").first())


def open_for(db: Session, professor: Professor | None) -> list[dict]:
    """The open classes this professor can take now, the soonest first: {"class", "summary", "look", "asked"}."""
    if professor is None or not professor.is_available or mode(db) == "off":
        return []
    from app.services import class_looks
    from app.services.class_views import class_summary
    from app.services.schedule_utils import class_start_dt, local_now

    now = local_now()
    groups = (db.query(ClassGroup).filter(ClassGroup.professor_id.is_(None), ClassGroup.status != ClassStatus.COMPLETED,
                                          ClassGroup.program_id.isnot(None)).all())
    found = [group for group in groups if may_take(db, professor, group)]
    found.sort(key=lambda group: (class_start_dt(group) or datetime.max, group.name or ""))
    return [{"class": group, "summary": class_summary(group, now), "look": class_looks.look(group),
             "asked": _asked(db, professor.id, group.id)} for group in found]


def _url(row: ClassTake) -> str:
    return f"/professors?take={row.id}#take-requests"


def _give(db: Session, group: ClassGroup, professor: Professor, how: str) -> None:
    """The class is theirs: the admin is told, then its candidates (who teaches them, how to write to them)."""
    from app.services.enrollment_service import tell_class_of_professor

    group.professor_id, group.professor_name = professor.id, professor.name
    program = group.program.name if group.program else ""
    db.add(Notification(recipient_role="admin", category="CLASS", title=f"{professor.name} took the class {group.name}",
                        message=(_t("{0} took {1} ({2}) from their space.", professor.name, group.name, program) if how == "now"
                                 else _t("You approved it: {0} teaches {1} ({2}).", professor.name, group.name, program))
                        + " " + _t("Its candidates are told who teaches them."), action_url=f"/classes/{group.id}"))
    db.commit()
    try:
        tell_class_of_professor(db, [group.id])
    except Exception:
        db.rollback()
        logger.exception("Class %s: its candidates could not be told who teaches them.", group.id)


def take(db: Session, professor: Professor, group: ClassGroup) -> tuple[str, ClassTake | None]:
    """The professor takes an open class: ("taken", None) when it is theirs now, ("asked", request) when the admin
    approves first. Raises ValueError with a sentence for the professor."""
    how = mode(db)
    if how == "off":
        raise ValueError(_t("Only the admin gives the classes: write to them in Messages."))
    if not may_take(db, professor, group):
        raise ValueError(_t("This class is no longer open to you: it has a professor, or its hours no longer suit you."))
    if how == "approve":
        row = _asked(db, professor.id, group.id)
        if row is None:
            row = ClassTake(professor_id=professor.id, class_group_id=group.id)
            db.add(row)
            db.flush()
            program = group.program.name if group.program else ""
            db.add(Notification(recipient_role="admin", category="CLASS_TAKE", title=f"{professor.name} asks to take the class {group.name}",
                                message=_t("{0} asks to take {1} ({2}): approve or refuse it.", professor.name, group.name, program)[:500],
                                action_url=_url(row), program_id=group.program_id))
            db.commit()
        return "asked", row
    _give(db, group, professor, "now")
    return "taken", None


def _settle(db: Session, row: ClassTake) -> None:
    for note in db.query(Notification).filter(Notification.action_url == _url(row)).all():
        note.is_read, note.status, note.read_at = True, "settled", datetime.utcnow()


def _tell(db: Session, row: ClassTake, text: str, subject: str) -> None:
    from app.services import team_messages
    from app.services.settings_service import public_base_url

    try:
        team_messages.send(db, f"professor:{row.professor_id}", text, ["app", "email"], author="The assistant", subject=subject,
                           cta=("Mon espace", f"{public_base_url(db).rstrip('/')}/teacher/space"))
    except Exception:
        db.rollback()
        logger.exception("Class take %s: the professor could not be told.", row.id)


def still_waiting(db: Session, row: ClassTake | None) -> bool:
    """A request the admin still has to decide: asked, and the class still open."""
    return row is not None and row.status == "requested" and is_open(db, db.get(ClassGroup, row.class_group_id))


def approve(db: Session, row: ClassTake, *, by: str = "Admin") -> str | None:
    """The class becomes theirs (checked again first). Returns what is wrong, or None."""
    professor, group = db.get(Professor, row.professor_id), db.get(ClassGroup, row.class_group_id)
    if row.status != "requested" or professor is None or group is None:
        return _t("This request is already decided.")
    if not may_take(db, professor, group):
        row.status, row.decided_by, row.decided_at = "closed", by, datetime.utcnow()
        _settle(db, row)
        db.commit()
        return _t("This class can no longer be theirs: it has a professor, or they are no longer free at its hours.")
    row.status, row.decided_by, row.decided_at = "approved", by, datetime.utcnow()
    _settle(db, row)
    _give(db, group, professor, "approve")
    first = ((professor.name or "").split() or [""])[0]
    _tell(db, row, f"Bonjour {first},\n\nC'est validé : la classe {group.name}"
                   + (f" ({group.program.name})" if group.program else "") + " est maintenant la vôtre. "
                   "Ses candidats savent que vous les accompagnez ; vous la retrouvez dans Mon espace.", f"La classe {group.name} est à vous")
    return None


def refuse(db: Session, row: ClassTake, *, by: str = "Admin", note: str = "") -> str | None:
    professor, group = db.get(Professor, row.professor_id), db.get(ClassGroup, row.class_group_id)
    if row.status != "requested" or professor is None or group is None:
        return _t("This request is already decided.")
    row.status, row.decided_by, row.decided_at = "refused", by, datetime.utcnow()
    row.decision_note = (note or "").strip()[:600] or None
    _settle(db, row)
    db.commit()
    first = ((professor.name or "").split() or [""])[0]
    _tell(db, row, f"Bonjour {first},\n\nVotre demande de prendre la classe {group.name} n'est pas acceptée pour le moment."
                   + (f"\n\n[box] {row.decision_note}" if row.decision_note else ""), f"Votre demande pour la classe {group.name}")
    return None


def waiting(db: Session) -> list[dict]:
    """The requests the admin decides, the oldest first: {"request", "professor", "class"}. A request whose class found a
    professor another way (or ended) is closed by itself."""
    found, closed = [], False
    for row in db.query(ClassTake).filter(ClassTake.status == "requested").order_by(ClassTake.created_at).all():
        professor, group = db.get(Professor, row.professor_id), db.get(ClassGroup, row.class_group_id)
        if professor is None or not is_open(db, group):
            row.status, row.decided_at = "closed", datetime.utcnow()
            _settle(db, row)
            closed = True
            continue
        found.append({"request": row, "professor": professor, "class": group})
    if closed:
        db.commit()
    return found
