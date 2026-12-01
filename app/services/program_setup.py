"""What a program gets by itself as soon as it is added: its level check, and its agent's first lesson.

- The level check (services/level_check.py) asks check questions at three steps (the bases, practice, advanced). The
  questions written by hand in level_bank.py cover the subjects taught so far. A program of another subject gets its
  own: written by the cloud model from its name and its weeks, then read a second time by the model WITHOUT the
  answers; only the questions whose right answer that second reading finds are kept (a wrong question would give a
  wrong level), and at least two per step, else it is tried again later. Until then its level check asks the
  candidate's experience, goal and topics, as before.
- Its agent (services/program_agents.py) exists from the start. It also learns once what the subject covers, its
  tools and the work it leads to, from the web (Google through the model), kept here with its sources. That is for
  the team (Yasmine, the program's agent in her window): candidates are answered from the centre's own records only.
The admin is told once both are ready. "Write them again" and "Learn again" on the program's page start over.
"""
from __future__ import annotations

import json
import logging
import random
import re
from datetime import datetime, timedelta

from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Program
from app.models.notification import Notification

logger = logging.getLogger(__name__)

TRIES = 3                          # a piece the model could not do is tried again, at most this many times
AGAIN_AFTER = timedelta(hours=6)
PER_STEP = 3                       # questions kept per step (the hand-written sets have about three)


class ProgramSetup(Base):
    """One program's level check questions (when the hand-written ones do not cover it) and its agent's lesson."""

    __tablename__ = "program_setups"

    program_id = Column(String, primary_key=True)
    level_state = Column(String, nullable=False, default="queued")    # bank | queued | ready | failed
    level_questions = Column(Text, nullable=True)                     # JSON [{"step", "question", "options"}]: the first option is right
    level_written_at = Column(DateTime, nullable=True)
    level_tries = Column(Integer, nullable=False, default=0)
    agent_state = Column(String, nullable=False, default="queued")    # queued | ready | failed
    agent_notes = Column(Text, nullable=True)                         # what it learnt about the subject
    agent_sources = Column(Text, nullable=True)                       # JSON [{"title", "url", "site"}]
    agent_learnt_at = Column(DateTime, nullable=True)
    agent_tries = Column(Integer, nullable=False, default=0)
    tried_at = Column(DateTime, nullable=True)
    told_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


# ------------------------------------------------------------------
# Which programs need what
# ------------------------------------------------------------------

def subject_of(program: Program | None, name: str | None = None) -> str | None:
    from app.services import level_bank

    return level_bank.subject_of(program.name if program else name, program.website_slug if program else None)


def of(db: Session, program: Program) -> ProgramSetup | None:
    return db.get(ProgramSetup, program.id)


def queue_missing(db: Session) -> int:
    """A row for every program that has none. The first time (the programs that existed before), nobody is told."""
    first_time = db.query(ProgramSetup.program_id).first() is None
    have = {program_id for (program_id,) in db.query(ProgramSetup.program_id).all()}
    added = 0
    for program in db.query(Program).all():
        if program.id in have:
            continue
        db.add(ProgramSetup(program_id=program.id, level_state="bank" if subject_of(program) else "queued", agent_state="queued",
                            told_at=datetime.utcnow() if first_time else None))
        added += 1
    if added:
        db.commit()
    return added


def _due(state: str, tries: int, tried_at: datetime | None, now: datetime) -> bool:
    if state == "queued":
        return True
    return state == "failed" and tries < TRIES and (tried_at is None or now - tried_at >= AGAIN_AFTER)


def work_one(db: Session, now: datetime | None = None) -> bool:
    """One piece of work for one program (its level check first, then its agent's lesson). False when nothing waits or
    the model is not there."""
    from app.services import cloud_model

    if not cloud_model.available():
        return False
    now = now or datetime.utcnow()
    for row in db.query(ProgramSetup).order_by(ProgramSetup.created_at).all():
        program = db.get(Program, row.program_id)
        if program is None:
            db.delete(row)
            db.commit()
            continue
        if _due(row.level_state, row.level_tries, row.tried_at, now):
            write_level(db, program, row)
            return True
        if _due(row.agent_state, row.agent_tries, row.tried_at, now):
            learn(db, program, row)
            return True
    return False


def work_for(program_id: str) -> None:
    """Background: what this program waits for, now (after "Write them again" or "Learn again")."""
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        program, row = db.get(Program, program_id), db.get(ProgramSetup, program_id)
        if program is None or row is None:
            return
        if row.level_state == "queued":
            write_level(db, program, row)
        if row.agent_state == "queued":
            learn(db, program, row)
    except Exception:
        db.rollback()
        logger.exception("Program %s: its level check or its agent could not be prepared.", program_id)
    finally:
        db.close()


# ------------------------------------------------------------------
# The level check
# ------------------------------------------------------------------

WRITE = ("Tu écris le test de niveau d'une formation, en français, pour placer un candidat avant qu'elle commence. "
         "Des questions à choix multiples sur le SUJET lui-même (jamais sur le centre, ses prix, ses dates ou ses formateurs), "
         "à trois niveaux : 1 = les bases (ce que sait quelqu'un qui a ouvert le sujet une fois), 2 = la pratique (ce que sait "
         "quelqu'un qui l'a utilisé), 3 = avancé (ce que sait quelqu'un qui a construit quelque chose de réel avec). "
         "Chaque question a UNE bonne réponse, sûre et vérifiable, et trois mauvaises réponses plausibles pour un débutant "
         "mais clairement fausses pour qui connaît. Pas de « toutes les réponses », pas de « aucune », pas de piège sur les mots. "
         "Questions et réponses courtes.")
WRITE_SCHEMA = {"type": "OBJECT", "properties": {"questions": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "step": {"type": "INTEGER"}, "question": {"type": "STRING"}, "right": {"type": "STRING"},
    "wrong": {"type": "ARRAY", "items": {"type": "STRING"}}}, "required": ["step", "question", "right", "wrong"]}}},
    "required": ["questions"]}
CHECK = ("Tu passes un test à choix multiples. Pour chaque question numérotée, réponds par la lettre de la bonne réponse. "
         "Si tu n'es pas sûr, réponds quand même ta meilleure lettre.")
CHECK_SCHEMA = {"type": "OBJECT", "properties": {"answers": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "n": {"type": "INTEGER"}, "letter": {"type": "STRING"}}, "required": ["n", "letter"]}}}, "required": ["answers"]}
_VAGUE = re.compile(r"\b(toutes? les r[ée]ponses|aucune (de ces|des) r[ée]ponses|all of the above|none of the above)\b", re.I)


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def fits(item: dict) -> dict | None:
    """A written question in the shape of the hand-written ones, or None when it cannot be fairly marked."""
    try:
        step = int(item.get("step"))
    except (TypeError, ValueError):
        return None
    question, right = _plain(item.get("question")), _plain(item.get("right"))
    wrong = [_plain(text) for text in (item.get("wrong") or []) if _plain(text)][:3]
    options = [right] + wrong
    if step not in (1, 2, 3) or len(wrong) != 3 or not question or not right:
        return None
    if len({option.lower() for option in options}) != 4 or any(len(option) > 160 for option in options) or len(question) > 240:
        return None
    if any(_VAGUE.search(option) for option in options) or right.lower() in question.lower():
        return None
    return {"step": step, "question": question, "options": options}


def _lettered(questions: list[dict]) -> tuple[str, list[str]]:
    """The questions with their options mixed and lettered (the same mix every time), and the right letter of each."""
    blocks, keys = [], []
    for number, item in enumerate(questions, 1):
        order = list(range(4))
        random.Random(item["question"]).shuffle(order)
        blocks.append(f"{number}. {item['question']}\n" + "\n".join(f"   {'ABCD'[place]}. {item['options'][index]}"
                                                                     for place, index in enumerate(order)))
        keys.append("ABCD"[order.index(0)])
    return "\n\n".join(blocks), keys


def second_reading(questions: list[dict]) -> list[bool]:
    """The model answers the questions without being told the answers: True where it finds the right one."""
    from app.services import cloud_model

    if not questions:
        return []
    text, keys = _lettered(questions)
    data = cloud_model.json_of(cloud_model.generate([{"role": "user", "parts": [{"text": text}]}], system=CHECK, schema=CHECK_SCHEMA,
                                                    temperature=0.0, models=cloud_model.READING, local=False)) or {}
    said = {}
    for item in data.get("answers") or []:
        if isinstance(item, dict):
            try:
                said[int(item.get("n"))] = str(item.get("letter") or "").strip().upper()[:1]
            except (TypeError, ValueError):
                continue
    return [said.get(number) == key for number, key in enumerate(keys, 1)]


def write_level(db: Session, program: Program, row: ProgramSetup) -> bool:
    """Write, check and keep the program's level check questions. True when they are ready."""
    from app.services import cloud_model, level_check

    row.tried_at, row.level_tries = datetime.utcnow(), (row.level_tries or 0) + 1
    topics = level_check.topics_of(db, program)
    asked = (f"Formation : « {program.name} »."
             + (f"\nCe qu'elle enseigne : {'; '.join(topics)}." if topics else "")
             + (f"\nDescription : {_plain(program.description)[:900]}" if getattr(program, "description", None) else "")
             + "\nÉcris 12 questions : 4 de niveau 1, 4 de niveau 2, 4 de niveau 3.")
    kept: list[dict] = []
    try:
        # Gemini only (local=False): a question the local model wrote and checked itself could give a wrong level.
        data = cloud_model.json_of(cloud_model.generate([{"role": "user", "parts": [{"text": asked}]}], system=WRITE,
                                                        schema=WRITE_SCHEMA, temperature=0.4, local=False)) or {}
        written = [item for item in (fits(entry) for entry in (data.get("questions") or []) if isinstance(entry, dict)) if item]
        sure = [item for item, ok in zip(written, second_reading(written)) if ok]
        for step in (1, 2, 3):
            kept += [item for item in sure if item["step"] == step][:PER_STEP]
    except Exception:
        logger.exception("Program %s: its level check could not be written.", program.id)
    if all(sum(1 for item in kept if item["step"] == step) >= 2 for step in (1, 2, 3)):
        row.level_state, row.level_questions, row.level_written_at = "ready", json.dumps(kept, ensure_ascii=False), datetime.utcnow()
    else:
        row.level_state = "failed"
    db.commit()
    tell_if_done(db, program, row)
    return row.level_state == "ready"


def questions_for(db: Session, program: Program | None, program_name: str) -> list[dict]:
    """The check questions of a program's level check: the hand-written ones of its subject, else the ones written for it
    and checked; none yet otherwise. In the shape of level_bank.questions_for."""
    from app.services import level_bank

    if program is None or subject_of(program):
        return level_bank.questions_for(program.name if program else program_name, program.website_slug if program else None)
    row = of(db, program)
    if row is None or row.level_state != "ready" or not row.level_questions:
        return []
    try:
        items = json.loads(row.level_questions)
    except ValueError:
        return []
    return [{"step": item["step"], "question": item["question"], "options": list(item["options"]), "correct_answer": 0} for item in items]


# ------------------------------------------------------------------
# The agent's lesson
# ------------------------------------------------------------------

def learn(db: Session, program: Program, row: ProgramSetup) -> bool:
    """What the subject covers, its tools and the work it leads to, from the web, kept with its sources. True when learnt."""
    from app.services import cloud_model

    row.tried_at, row.agent_tries = datetime.utcnow(), (row.agent_tries or 0) + 1
    found = None
    try:
        found = cloud_model.search(f"Formation « {program.name} » : ce qu'on y apprend, les outils utilisés et les métiers auxquels elle mène")
    except Exception:
        logger.exception("Program %s: its agent could not read the web.", program.id)
    text = _plain((found or {}).get("text"))
    if len(text) >= 80:
        sources = [{"title": _plain(item.get("title"))[:160], "url": str(item.get("url") or "")[:500], "site": _plain(item.get("site"))[:80]}
                   for item in (found.get("sources") or [])[:6] if isinstance(item, dict)]
        row.agent_state, row.agent_notes = "ready", text[:4000]
        row.agent_sources, row.agent_learnt_at = json.dumps(sources, ensure_ascii=False), datetime.utcnow()
    else:
        row.agent_state = "failed"
    db.commit()
    tell_if_done(db, program, row)
    return row.agent_state == "ready"


def notes_for_team(db: Session, program: Program) -> str | None:
    row = of(db, program)
    return row.agent_notes if row is not None and row.agent_state == "ready" else None


# ------------------------------------------------------------------
# The admin
# ------------------------------------------------------------------

def _settled(state: str, tries: int) -> bool:
    return state in ("bank", "ready") or (state == "failed" and tries >= TRIES)


def tell_if_done(db: Session, program: Program, row: ProgramSetup) -> None:
    """Once both pieces are done (or given up), the admin is told, once."""
    if row.told_at is not None or not (_settled(row.level_state, row.level_tries) and _settled(row.agent_state, row.agent_tries)):
        return
    level = {"bank": "Its level check uses the questions written by hand for its subject.",
             "ready": f"Its level check has {len(json.loads(row.level_questions or '[]'))} questions, written and checked.",
             "failed": "Its level check asks experience, goal and topics only, until checked questions are written."}[row.level_state]
    agent = ("Its agent learnt about the subject from the web." if row.agent_state == "ready"
             else "Its agent knows the program's records; the web could not be read.")
    db.add(Notification(recipient_role="admin", category="PROGRAM", title=f"{program.name}: its level check and its agent are ready",
                        message=f"{level} {agent}", action_url=f"/programs/{program.id}#level-agent", program_id=program.id))
    row.told_at = datetime.utcnow()
    db.commit()


def start_over(db: Session, program: Program, part: str) -> None:
    """"Write them again" (part "level") or "Learn again" (part "agent"): queued now, and done in the background."""
    from app.services.background import run_in_background

    row = of(db, program)
    if row is None:
        row = ProgramSetup(program_id=program.id, level_state="bank" if subject_of(program) else "queued", agent_state="queued",
                           told_at=datetime.utcnow())
        db.add(row)
    if part == "level" and not subject_of(program):
        row.level_state, row.level_tries = "queued", 0
    if part == "agent":
        row.agent_state, row.agent_tries = "queued", 0
    db.commit()
    run_in_background(work_for, program.id)


def view(db: Session, program: Program) -> dict:
    """For the program's page: where its level check's questions come from (and them), and what its agent learnt."""
    from app.services import level_bank

    row = of(db, program)
    subject = subject_of(program)
    questions = questions_for(db, program, program.name)
    try:
        sources = json.loads(row.agent_sources or "[]") if row is not None else []
    except ValueError:
        sources = []
    return {"level": {"state": "bank" if subject else (row.level_state if row is not None else "queued"),
                      "subject": level_bank.SUBJECTS[subject][0] if subject else None, "questions": questions,
                      "written_at": row.level_written_at if row is not None else None},
            "agent": {"state": row.agent_state if row is not None else "queued", "sources": sources,
                      "learnt_at": row.agent_learnt_at if row is not None else None}}
