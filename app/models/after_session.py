"""What goes after the sessions (services/after_sessions.py): each message sent once, the candidates' rating of a
session (from the QR code sent after it), and the certificates (each with a code anyone can check)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Float, Integer, String, Text

from app.database import Base


class FollowupSend(Base):
    """One message after the sessions, kept the moment it goes, so it never goes twice; "since:<kind>" rows say from
    when a kind is on (what ended before is never sent)."""
    __tablename__ = "followup_sends"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    key = Column(String, nullable=False, unique=True, index=True)      # "<kind>:<what>:<whom>"
    kind = Column(String, nullable=False, index=True)                  # session_qr | review_qr | certificate | sessions_done | since
    registration_id = Column(String, nullable=True, index=True)
    status = Column(String, nullable=True)                             # sent | failed | off
    at = Column(DateTime, default=datetime.utcnow, index=True)


class SessionRating(Base):
    """A candidate's word on one session: the stars and a few words, from the link (and its QR code) sent after it."""
    __tablename__ = "session_ratings"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    token = Column(String, nullable=False, unique=True, index=True)
    session_id = Column(String, nullable=False, index=True)
    class_group_id = Column(String, nullable=False, index=True)
    registration_id = Column(String, nullable=True, index=True)
    candidate_id = Column(String, nullable=True, index=True)
    stars = Column(Integer, nullable=True)
    words = Column(Text, nullable=True)
    asked_at = Column(DateTime, default=datetime.utcnow)
    answered_at = Column(DateTime, nullable=True)


class Certificate(Base):
    """A certificate of completion: what it says, and its code (the QR code on it leads to /certificate/<code>)."""
    __tablename__ = "certificates"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    code = Column(String, nullable=False, unique=True, index=True)
    registration_id = Column(String, nullable=False, unique=True, index=True)
    candidate_id = Column(String, nullable=True, index=True)
    full_name = Column(String, nullable=False)
    program_name = Column(String, nullable=False)
    class_name = Column(String, nullable=True)
    started_on = Column(DateTime, nullable=True)
    ended_on = Column(DateTime, nullable=True)
    hours = Column(Float, nullable=True)
    file_id = Column(String, nullable=True)                            # the PDF (email_files)
    issued_at = Column(DateTime, default=datetime.utcnow)
