"""The test copy: the application on a sample centre of its own, where nothing it sends leaves this computer.

Started by `python -m app.sandbox_run` (start_test_copy.bat, or the button on System › Control room) on port 8010: the
same code as the real application, on its own database (data/test_copy/app.db) filled with a sample centre
(sandbox_world.py) and its own folders. Its ways out are fakes: every email, WhatsApp message and SMS it sends is kept
in data/test_copy/sent.db and shown on /test-copy (“What it sent”), its links working in this copy. No mailbox is read,
no phone, WhatsApp number, Firebase or Facebook page is reached. The real application and its data are never touched:
only the admins' sign-ins are copied from it, so the same password opens the copy.

On /test-copy the admin writes as any sample person (a candidate, a professor, a team member, somebody not registered
yet) by email, WhatsApp, SMS or a message in the application: it goes through exactly what a real message goes through,
and every answer lands in “What it sent”. The automatic work (reminders, classes, questions) can be run at once, and the
whole sample centre made again.
"""
from __future__ import annotations

import email
import email.policy
import json
import logging
import os
import re
import threading
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

logger = logging.getLogger(__name__)

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ON = os.getenv("SANDBOX") == "1"
FOLDER = os.getenv("TEST_COPY_FOLDER") or os.path.join(PROJECT, "data", "test_copy")
PORT = int(os.getenv("TEST_COPY_PORT") or 8010)
DOMAIN = "test-copy.local"
COOKIE = "nantra_test_copy_session"          # its own sign-in cookie: the real application's stays as it is

_Base = declarative_base()
_engine = None
_Sent = None
_lock = threading.Lock()


class SentMessage(_Base):
    """What the test copy “sent”: kept here instead of leaving."""
    __tablename__ = "test_copy_sent"

    id = Column(Integer, primary_key=True, autoincrement=True)
    at = Column(DateTime, default=datetime.utcnow, nullable=False)
    way = Column(String, nullable=False)              # email | whatsapp | sms
    to = Column(String, nullable=False)
    subject = Column(String, nullable=True)
    text = Column(Text, nullable=True)
    files = Column(Text, nullable=True)               # JSON list of file names
    marker = Column(String, nullable=True)            # "built": the line that says a new sample centre was made


def _store():
    global _engine, _Sent
    if _Sent is None:
        os.makedirs(FOLDER, exist_ok=True)
        _engine = create_engine(f"sqlite:///{os.path.join(FOLDER, 'sent.db').replace(os.sep, '/')}", connect_args={"check_same_thread": False})
        _Base.metadata.create_all(_engine)
        _Sent = sessionmaker(bind=_engine)
    return _Sent()


def record(way: str, to: str, subject: str | None, text: str | None, files: list[str] | None = None, marker: str | None = None) -> None:
    with _lock:
        store = _store()
        try:
            store.add(SentMessage(way=way, to=(to or "")[:300], subject=(subject or "")[:300] or None, text=(text or "")[:20000],
                                  files=json.dumps(files or [], ensure_ascii=False), marker=marker))
            store.commit()
        finally:
            store.close()


def sent(limit: int = 80, after: int = 0) -> list[dict]:
    store = _store()
    try:
        rows = (store.query(SentMessage).filter(SentMessage.id > after).order_by(SentMessage.id.desc()).limit(limit).all())
        return [{"id": row.id, "at": row.at, "way": row.way, "to": row.to, "subject": row.subject or "", "text": row.text or "",
                 "files": json.loads(row.files or "[]"), "marker": row.marker} for row in rows]
    finally:
        store.close()


def clear_sent() -> None:
    with _lock:
        store = _store()
        try:
            store.query(SentMessage).delete()
            store.commit()
        finally:
            store.close()


# ------------------------------------------------------------------
# The fake ways out
# ------------------------------------------------------------------

class FakeMailServer:
    """Stands for the mail server: what the application sends is kept, nothing goes out."""

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def ehlo(self, *args, **kwargs):
        return (250, b"ok")

    def starttls(self, *args, **kwargs):
        return (220, b"ok")

    def login(self, *args, **kwargs):
        return (235, b"ok")

    def quit(self):
        return (221, b"bye")

    close = quit

    def sendmail(self, sender, recipients, message, *args, **kwargs):
        parsed = email.message_from_string(message if isinstance(message, str) else message.decode("utf-8", "replace"), policy=email.policy.default)
        self.send_message(parsed, sender, recipients)
        return {}

    def send_message(self, message, sender=None, recipients=None, *args, **kwargs):
        body = message.get_body(preferencelist=("plain",))
        text = body.get_content() if body is not None else ""
        if not text.strip():
            html = message.get_body(preferencelist=("html",))
            text = re.sub(r"<[^>]+>", " ", html.get_content()) if html is not None else ""
        files = [part.get_filename() for part in message.iter_attachments() if part.get_filename()]
        to = ", ".join(recipients) if isinstance(recipients, (list, tuple)) else (recipients or str(message.get("To") or ""))
        record("email", to, str(message.get("Subject") or ""), text.strip(), files)
        return {}


def _no_mailbox(base):
    class NoMailbox(base):
        """No mailbox in the test copy: opening one fails, as a server that cannot be reached would."""

        def __init__(self, *args, **kwargs):
            raise OSError("The test copy reads no mailbox.")

    return NoMailbox


def _whatsapp_send(phone, text: str, *, free: bool = False):
    from app.database import let_others_write
    from app.services import whatsapp

    let_others_write()
    number = whatsapp.normalise(phone)
    if number is None:
        return "This phone number cannot be used on WhatsApp.", None
    record("whatsapp", number, None, whatsapp.as_message(text))
    return None, f"test-copy-wa-{uuid.uuid4().hex[:12]}"


def _sms_send(phone, text: str):
    from app.database import let_others_write
    from app.services import whatsapp

    let_others_write()
    number = whatsapp.normalise(phone)
    if number is None:
        return "This phone number cannot receive an SMS.", None
    record("sms", number, None, (text or "")[:1500])
    return None, f"test-copy-sms-{uuid.uuid4().hex[:12]}"


_hooks: dict = {}


def _sms_connect(url: str):
    from app.services import sms

    for event in sms.EVENTS:
        _hooks[event] = {"id": "nantra-" + event.replace(":", "-"), "url": url, "event": event}
    return True, "Test copy: the pretend phone now tells the application what it receives (nothing left this computer)."


def install() -> None:
    """In the test copy, before anything can send: the fakes in place of the mail server, WhatsApp and the SMS phone."""
    import imaplib
    import smtplib

    from app.services import auth, sms, whatsapp

    smtplib.SMTP = FakeMailServer
    smtplib.SMTP_SSL = FakeMailServer
    imaplib.IMAP4_SSL = _no_mailbox(imaplib.IMAP4_SSL if isinstance(imaplib.IMAP4_SSL, type) else imaplib.IMAP4)
    imaplib.IMAP4 = _no_mailbox(imaplib.IMAP4)
    from app.scheduler import jobs

    jobs.mailbox_tick = lambda: None           # no mailbox to read: the messages are written on /test-copy
    whatsapp.send_tracked = _whatsapp_send
    whatsapp.download_media = lambda *args, **kwargs: None
    sms.send_tracked = _sms_send
    # The Android phone of the test copy is pretend: it answers, and keeps the webhooks it is given, without the network.
    sms.webhooks = lambda: (list(_hooks.values()), None)
    sms.connect_webhooks = _sms_connect
    sms.test_connection = lambda url=None: (True, "Test copy: the pretend phone answers (nothing leaves this computer).")
    auth.COOKIE = COOKIE
    _store().close()
    logger.warning("Test copy: nothing it sends leaves this computer (data in %s).", FOLDER)


# ------------------------------------------------------------------
# The sample people, and writing as one of them
# ------------------------------------------------------------------

WAYS = ("email", "whatsapp", "sms", "app")


def people(db: Session) -> list[dict]:
    """Everyone of the sample centre one can write as: {"key", "kind", "name", "email", "phone", "line", "ways", "url"}."""
    from app.models import Candidate, Professor, User
    from app.models.registration import RegistrationStatus

    found = []
    for candidate in db.query(Candidate).order_by(Candidate.full_name).all():
        lines = []
        for registration in candidate.registrations:
            if registration.status == RegistrationStatus.CANCELLED:
                continue
            group = registration.class_group
            state = (f"{group.name} · {getattr(group.status, 'value', group.status)}" if group is not None
                     else "no class" + (" · not paid" if (registration.remaining_amount or 0) > 0.01 else " · paid"))
            lines.append(f"{registration.program_name}: {state}")
        found.append({"key": f"candidate:{candidate.id}", "kind": "candidate", "name": candidate.full_name or candidate.email,
                      "email": candidate.email, "phone": candidate.phone, "line": "; ".join(lines) or "registered to nothing",
                      "ways": ["email", "whatsapp", "sms"], "url": f"/candidate/{candidate.id}"})
    for professor in db.query(Professor).order_by(Professor.name).all():
        found.append({"key": f"professor:{professor.id}", "kind": "professor", "name": professor.name, "email": professor.email,
                      "phone": professor.phone, "line": f"Professor · {professor.specialties or ''}", "ways": list(WAYS),
                      "url": f"/professors/{professor.id}"})
    for user in db.query(User).filter(User.role == "staff").order_by(User.name).all():
        found.append({"key": f"member:{user.id}", "kind": "member", "name": user.name, "email": user.email, "phone": user.phone,
                      "line": "Team member", "ways": ["email", "app"] + (["whatsapp", "sms"] if user.phone else []), "url": "/settings/team"})
    for index, (name, address, phone) in enumerate(STRANGERS):
        found.append({"key": f"stranger:{index}", "kind": "stranger", "name": name, "email": address, "phone": phone,
                      "line": "Not registered yet", "ways": ["email", "whatsapp", "sms"], "url": None})
    return found


STRANGERS = (("Nadia Visiteuse", f"nadia@{DOMAIN}", "+216 29 000 299"), ("Youssef Curieux", f"youssef@{DOMAIN}", "+216 29 000 298"))


def write_as(db: Session, key: str, way: str, text: str, *, subject: str = "", upload: tuple[str, str, bytes] | None = None) -> str:
    """Someone of the sample centre writes to it, the way a real message arrives. Returns what was done, for the page."""
    from app.models import User
    from app.services import email_assistant, team_messages, whatsapp_inbox

    person = next((item for item in people(db) if item["key"] == key), None)
    text = (text or "").strip()
    if person is None:
        raise ValueError("Choose who writes.")
    if not text and upload is None:
        raise ValueError("Write the message first.")
    if way not in person["ways"]:
        raise ValueError(f"{person['name']} cannot write that way.")
    if way == "email":
        if not person["email"]:
            raise ValueError(f"{person['name']} has no email address.")
        email_assistant.ingest_inbound(db, sender=person["email"], subject=subject or "Question", body=text,
                                       message_id=f"<copy-{uuid.uuid4().hex}@{DOMAIN}>", attachments=[upload] if upload else None)
        db.commit()
        return f"{person['name']} wrote by email."
    if way in ("whatsapp", "sms"):
        if not person["phone"]:
            raise ValueError(f"{person['name']} has no phone number.")
        if way == "whatsapp":
            message = whatsapp_inbox.receive(db, phone=person["phone"], text=text, wa_id=f"test-copy-{uuid.uuid4().hex}", name=person["name"])
        else:
            message = whatsapp_inbox.receive_sms(db, phone=person["phone"], text=text, sms_id=f"test-copy-{uuid.uuid4().hex}")
        if message is not None and upload is not None:
            from app.services import email_files

            kept = email_files.store_inbound(db, [upload])
            if kept:
                message.attachments = json.dumps([email_files.describe(file) for file in kept], ensure_ascii=False)
        db.commit()
        if message is not None:
            email_assistant.queue_processing(message.id)
        return f"{person['name']} wrote on {'WhatsApp' if way == 'whatsapp' else 'SMS'}."
    if person["kind"] == "professor":
        team_messages.receive(db, f"professor:{key.split(':', 1)[1]}", text, "app", name=person["name"])
    else:
        user = db.get(User, key.split(":", 1)[1])
        team_messages.member_write(db, user, text)
    db.commit()
    return f"{person['name']} wrote in the application."


# ------------------------------------------------------------------
# A Control room test, prepared: who writes, which way, what
# ------------------------------------------------------------------

_QUOTED = re.compile(r"[“«\"]\s*([^”»\"]{3,400}?)\s*[”»\"]")


def _raw_test(db: Session, key: str) -> dict | None:
    from app.services import automations, test_book

    for release in test_book.NEWS:
        for item in release["items"]:
            if item["key"] == key:
                return {"steps": [step["en"] for step in item["steps"]], "expect": item["expect"]["en"], "url": item["url"],
                        "title": item["title"]["en"]}
    if key.startswith("page:") and key[5:] in test_book.PAGES:
        steps, expect = test_book.PAGES[key[5:]]
        return {"steps": [step["en"] for step in steps], "expect": expect["en"], "url": key[5:]}
    if key.startswith("auto:") and key[5:] in test_book.AUTO:
        item = next((one for one in automations.listing(db) if one.get("key") == key[5:]), None)
        return {"steps": [test_book.AUTO[key[5:]]["en"]], "expect": "", "url": (item or {}).get("change")}
    return None


def prepared(db: Session, key: str) -> dict | None:
    """What to write for a test of the Control room: {"who", "way", "text", "subject"}, guessed from its steps."""
    raw = _raw_test(db, key or "")
    if raw is None:
        return None
    said = " ".join(raw["steps"])
    low = f"{raw.get('title') or ''} {said}".lower()
    found = people(db)

    def first(kind: str, hint: str | None = None):
        rows = [item for item in found if item["kind"] == kind and (hint is None or hint in item["line"].lower() or hint in item["name"].lower())]
        return rows[0]["key"] if rows else None

    who = next((item["key"] for item in found if re.search(rf"\b{re.escape(item['name'].split()[0].lower())}\b", said.lower())), None)
    if who is not None:
        pass                                  # a sample person named in the steps (“Write as Nadia Visiteuse…”)
    elif re.search(r"not registered|somebody who is not|a stranger|not a candidate", low):
        who = first("stranger")
    elif re.search(r"\bprofessor\b", low) and not re.search(r"candidate", low):
        who = next((item["key"] for item in found if item["kind"] == "professor" and "nour" in item["name"].lower()), None) or first("professor")
    elif "team member" in low:
        who = first("member")
    elif re.search(r"first month|second program", low):
        who = _by_name(found, "karim")
    elif re.search(r"has not started|not started", low):
        who = _by_name(found, "omar")
    elif re.search(r"unpaid|not paid", low):
        who = _by_name(found, "rim")
    elif re.search(r"finishes|ended|is over", low):
        who = _by_name(found, "sara")
    elif "online session" in low:
        who = _by_name(found, "yara")
    who = who or _by_name(found, "lina") or (found[0]["key"] if found else None)
    way = "whatsapp" if "whatsapp" in low else "sms" if re.search(r"\bsms\b", low) else ("app" if "in the application" in low and who and who.startswith(("professor:", "member:")) else "email")
    quoted = _QUOTED.search(said)
    return {"who": who, "way": way, "text": quoted.group(1).strip() if quoted else "", "subject": "Question", "steps": raw["steps"],
            "url": raw.get("url")}


def _by_name(found: list[dict], name: str) -> str | None:
    return next((item["key"] for item in found if item["kind"] == "candidate" and name in (item["name"] or "").lower()), None)


# ------------------------------------------------------------------
# The automatic work now, and a new sample centre
# ------------------------------------------------------------------

def run_jobs(wait: bool = False) -> None:
    """The work the application does by itself every minute or hour, done once now (in the background unless `wait`)."""
    def work():
        from app.scheduler import jobs

        for name in ("class_lifecycle_tick", "reminders_quick_tick", "reminders_tick", "weekly_questions_tick", "check_payments", "training_reminders"):
            job = getattr(jobs, name, None)
            if job is None:
                continue
            try:
                job()
            except Exception:
                logger.exception("Test copy: %s failed", name)

    if wait:
        work()
    else:
        threading.Thread(target=work, name="test-copy-jobs", daemon=True).start()


def rebuild(db: Session) -> dict:
    """Everything of the sample centre removed and made again (the admins' sign-ins stay); what it sent is kept."""
    from sqlalchemy import text as sql

    from app.database import Base
    from app.services import sandbox_world

    keep = {"users", "user_sessions"}
    with db.bind.begin() as connection:
        if connection.dialect.name == "sqlite":
            connection.execute(sql("PRAGMA foreign_keys=OFF"))
        for table in reversed(Base.metadata.sorted_tables):
            if table.name not in keep:
                connection.execute(table.delete())
        connection.execute(sql("DELETE FROM users WHERE role != 'admin'"))
        connection.execute(sql("DELETE FROM user_sessions WHERE user_id NOT IN (SELECT id FROM users)"))
    db.expire_all()
    return sandbox_world.build(db)
