"""What a professor answered a candidate (services/course_questions.py): every answer that went, the professor's own or
an earlier one the system gave again by itself, so the admin can read each conversation and warn the professor."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, String, Text

from app.database import Base


class ProfessorAnswer(Base):
    __tablename__ = "professor_answers"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    professor_id = Column(String, nullable=True, index=True)       # who wrote the answer
    candidate_id = Column(String, nullable=True, index=True)       # who got it
    question_email_id = Column(String, nullable=True, index=True)  # the candidate's message (candidate_emails)
    team_message_id = Column(String, nullable=True)                # the question as the professor got it (team_messages)
    entry_id = Column(String, nullable=True, index=True)           # the answer learnt from it, or the one given again
    thread_id = Column(String, nullable=True)
    class_name = Column(String, nullable=True)
    program_name = Column(String, nullable=True)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)                          # what the candidate got
    written = Column(Text, nullable=True)                          # the professor's own words, when they were reworded
    how = Column(String, nullable=False, default="professor")      # professor | email (their email) | again (the system, by itself)
    ways = Column(String, nullable=True)                           # email,whatsapp,sms: how it went
    learnt = Column(Boolean, nullable=False, default=False)        # kept for the next candidates who ask the same
    warning = Column(Text, nullable=True)                          # the admin's word to the professor about it
    warned_at = Column(DateTime, nullable=True)
    warned_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
