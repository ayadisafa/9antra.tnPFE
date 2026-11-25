"""The test copy: the application on a sample centre of its own, where nothing it sends leaves this computer. Its ways
out are fakes (the mail server, WhatsApp, the SMS phone) and every message lands in “What it sent”; the sample centre
has programs, professors, a team member, classes in every state and candidates at every step; the admin writes as any
of them (email, WhatsApp, SMS, a message in the application) and the real processing answers: how paying works on
WhatsApp in Tunisian, a course question from a class not started, a stranger's wish to register on WhatsApp (the
request with their number, the form filled in), a professor's absence; the automatic work runs at once; each test of
the Control room is prepared (who, how, what); the sample centre is made again; in the real application the page only
starts it. Runs on a COPY made from an EMPTY database; nothing leaves this machine."""
import os
import sqlite3
import tempfile
from datetime import timedelta
from urllib.parse import unquote_plus

import testenv

WORK = testenv.WORK
os.makedirs(WORK, exist_ok=True)
EMPTY = os.path.join(WORK, "test_copy_empty.db")
if os.path.exists(EMPTY):
    os.remove(EMPTY)
sqlite3.connect(EMPTY).close()
testenv.prepare("test_copy", source=EMPTY)
check = testenv.Checks()

COPY = os.path.join(WORK, "test_copy_folder")
REAL = os.path.join(WORK, "test_copy_real_accounts.db")
os.environ.update({
    "SANDBOX": "1", "TEST_COPY_FOLDER": COPY, "TEST_COPY_PORT": "8010", "PUBLIC_BASE_URL": "http://127.0.0.1:8010",
    "TEST_COPY_ACCOUNTS_FROM": REAL, "SMTP_EMAIL": "centre@test-copy.local", "SMTP_PASSWORD": "test-copy",
    "WHATSAPP_TOKEN": "test-copy", "WHATSAPP_PHONE_ID": "test-copy", "SMS_GATEWAY_URL": "http://sms.test-copy.local",
    "SMS_GATEWAY_USER": "test-copy", "SMS_GATEWAY_PASSWORD": "test-copy",
})
import shutil

shutil.rmtree(COPY, ignore_errors=True)

import app.main as main

main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient

from app import sandbox_run
from app.database import SessionLocal
from app.models import Candidate, ClassGroup, ClassStatus, Notification, Professor, Program, User
from app.models.email_thread import EmailThread
from app.models.professor_absence import ProfessorAbsence
from app.models.registration import PaymentStatus, Registration, RegistrationStatus
from app.services import auth, course_requests, email_assistant as ea, notification_fixes, sandbox, sandbox_world, sms, whatsapp
from app.services.schedule_utils import class_start_dt, local_now

ea.model_available = lambda: False

# ---- A. Nothing can leave ----
import imaplib
import smtplib

check("the test copy is on, and its ways out are fakes", sandbox.ON and smtplib.SMTP_SSL is sandbox.FakeMailServer and smtplib.SMTP is sandbox.FakeMailServer
      and whatsapp.send_tracked is sandbox._whatsapp_send and sms.send_tracked is sandbox._sms_send)
try:
    imaplib.IMAP4_SSL("imap.gmail.com")
    refused = False
except OSError:
    refused = True
check("…no mailbox can be opened", refused)
check("…its sign-in cookie is its own (the real application's stays signed in)", auth.COOKIE == sandbox.COOKIE != "nantra_session")
env = sandbox_run.environment(8010)
check("the launcher overrides every real key before the application starts", env["SANDBOX"] == "1" and env["SMTP_EMAIL"].endswith("test-copy.local")
      and env["IMAP_EMAIL"] == "" and env["FACEBOOK_PAGE_ACCESS_TOKEN"] == "" and env["WHATSAPP_TOKEN"] == "test-copy"
      and "data" in env["DATABASE_URL"] and "test_copy" in env["DATABASE_URL"] and env["FIREBASE_CREDENTIALS_PATH"].endswith("no_firebase_key.json"))

# ---- B. The sample centre ----
if os.path.exists(REAL):
    os.remove(REAL)
real = sqlite3.connect(REAL)
real.execute("CREATE TABLE users (email TEXT, name TEXT, password_hash TEXT, role TEXT, is_active INTEGER)")
real.execute("INSERT INTO users VALUES (?, ?, ?, 'admin', 1)", ("owner@example.com", "Owner Admin", auth.hash_password("owner-password-1")))
real.execute("INSERT INTO users VALUES (?, ?, ?, 'professor', 1)", ("real.prof@example.com", "Real Prof", auth.hash_password("whatever-1")))
real.commit()
real.close()
db = SessionLocal()
check("an empty database has no sample centre yet", not sandbox_world.built(db))
made = sandbox_world.build(db)
db.expire_all()
check("the sample centre is made", sandbox_world.built(db) and made["classes"] == 5 and made["candidates"] == 8, made)
check("only the real admins' sign-ins are taken (not its professors)", db.query(User).filter(User.email == "owner@example.com", User.role == "admin").count() == 1
      and db.query(User).filter(User.email == "real.prof@example.com").count() == 0)
check("a professor and a team member (Payments only) can sign in", db.query(User).filter(User.role == "professor").count() == 1
      and db.query(User).filter(User.role == "staff").count() == 1)
check("three programs with their weeks", {program.name for program in db.query(Program).all()} >= {"Python", "DevOps", "Marketing Digital"})
groups = db.query(ClassGroup).all()
by_state = sorted(getattr(group.status, "value", group.status) for group in groups)
check("classes in every state: running, starting soon, ended", by_state.count("ongoing") == 3 and by_state.count("not_started") == 1 and by_state.count("completed") == 1, by_state)
now = local_now()
soon = next(group for group in groups if group.status == ClassStatus.NOT_STARTED)
check("…the one starting soon starts in 7 days (the countdown)", class_start_dt(soon).date() == now.date() + timedelta(days=7), class_start_dt(soon))
rim = db.query(Candidate).filter(Candidate.full_name == "Rim Jlassi").one()
rim_reg = rim.registrations[0]
check("a candidate registered yesterday, not paid: the payment reminder is due", rim_reg.payment_status == PaymentStatus.UNPAID
      and rim_reg.class_group_id is None and rim_reg.reminder_sent_at is None)
karim = db.query(Candidate).filter(Candidate.full_name == "Karim Haddad").one()
check("a candidate in their first month with a second program to pay (the calendar)",
      sorted((item.program_name, item.status.value) for item in karim.registrations) == [("DevOps", "pending"), ("Python", "assigned")])
lina = db.query(Candidate).filter(Candidate.full_name == "Lina Mansour").one()
run = lina.registrations[0].class_group
check("the running class has its week-1 notes, a file and its questions", course_requests.files_of(db, run, 1) and not course_requests.allowed(run))
sent = sandbox.sent()
check("its week's questions went (caught, not sent)", sum(1 for row in sent if row["way"] == "email" and "questions de la semaine 1" in row["subject"]) == 3,
      [row["subject"] for row in sent])
check("…the level check to the one whose class has not started", any(row["to"] == "omar@test-copy.local" and "avant de commencer" in row["subject"] for row in sent)
      and not any(row["to"] == "lina@test-copy.local" and "avant de commencer" in row["subject"] for row in sent))
check("…and a line says a new sample centre was made", any(row["marker"] == "built" for row in sent))

# ---- C. The pages ----
admin = TestClient(main.app, follow_redirects=False)
admin.post("/login", data={"email": "owner@example.com", "password": "owner-password-1"})
page = admin.get("/test-copy")
check("the test copy's page opens for the admin", page.status_code == 200 and "Write as…" in page.text and "Lina Mansour" in page.text
      and "nour-test-copy" in page.text and "What it sent" in page.text, page.status_code)
check("a green bar on every page says it is the test copy", "Nothing it sends leaves this computer." in admin.get("/classes/").text)
control = admin.get("/system/control").text
check("every test of the Control room has “Try it here”", control.count("Try it here") >= 20 and "cr-safe is-copy" in control)
prepared = sandbox.prepared(db, "new:how-it-works")
check("a test is prepared: who writes, how, what", prepared["who"] == f"candidate:{lina.id}" and prepared["way"] == "email"
      and prepared["text"].startswith("Bonjour, comment se fait le paiement"), prepared)
check("…a professor's test is written as the professor", sandbox.prepared(db, "new:absence-message")["who"].startswith("professor:"))
check("…a stranger's on WhatsApp", sandbox.prepared(db, "new:register-whatsapp")["who"].startswith("stranger:")
      and sandbox.prepared(db, "new:register-whatsapp")["way"] == "whatsapp")
page = admin.get("/test-copy", params={"test": "new:how-it-works"}).text
check("…and the page opens with it filled in", "Bonjour, comment se fait le paiement" in page and f'value="candidate:{lina.id}" data-ways' in page)

# ---- D. Writing as them: email and WhatsApp, answered as for real ----
before = len(sandbox.sent(limit=500))
response = admin.post("/test-copy/write", data={"who": f"candidate:{lina.id}", "way": "email", "subject": "Paiement", "text": "Bonjour, comment se fait le paiement ?"})
new = sandbox.sent(limit=500)[: len(sandbox.sent(limit=500)) - before]
check("an email written as a candidate is answered, the answer caught", response.status_code == 303
      and any(row["to"] == "lina@test-copy.local" and "prix par mois" in row["text"] for row in new), [row["text"][:80] for row in new])
sandbox.write_as(db, f"candidate:{lina.id}", "whatsapp", "kifech nkhallas ?")
db.expire_all()
latest = sandbox.sent(limit=5)
check("a candidate's WhatsApp is answered on WhatsApp, in Tunisian", any(row["way"] == "whatsapp" and row["to"] == "+21629000201"
                                                                         and "Soum el formation" in row["text"] for row in latest), [row["text"][:80] for row in latest])
check("…and kept in their WhatsApp conversation in the Inbox", db.query(EmailThread).filter(EmailThread.candidate_id == lina.id, EmailThread.channel == "whatsapp").count() == 1)
omar = db.query(Candidate).filter(Candidate.full_name == "Omar Gharbi").one()
sandbox.write_as(db, f"candidate:{omar.id}", "whatsapp", "Quelle est la différence entre une liste et un tuple ?")
check("a course question on WhatsApp from a class not started is told when it starts", any(row["way"] == "whatsapp" and row["to"] == "+21629000204"
                                                                                            and "commence le" in row["text"] for row in sandbox.sent(limit=4)))

# ---- E. Somebody not registered asks for a place on WhatsApp ----
sandbox.write_as(db, "stranger:0", "whatsapp", "Bonjour, je veux m'inscrire à la formation Python")
db.expire_all()
request = (db.query(Notification).filter(Notification.category == "REGISTRATION_REQUEST").order_by(Notification.created_at.desc()).first())
check("a stranger's wish to register on WhatsApp becomes the admin's request, with their number", request is not None
      and (request.payload or {}).get("phone") == "+21629000299" and request.title == "Asks to register: Python", request.title if request else None)
fix = notification_fixes.fix_for(db, request)
check("…one button opens the form to add them, filled in", fix is not None and fix["label"] == "Add them in Python" and "phone=%2B21629000299" in fix["url"], fix)
page = admin.get(fix["url"]).text
check("…with their name, number and program", 'value="Nadia Visiteuse"' in page and 'value="+21629000299"' in page and "selected>Python" in page)
check("…and they got the registration form's link on WhatsApp", any(row["way"] == "whatsapp" and row["to"] == "+21629000299" for row in sandbox.sent(limit=4)))

# ---- F. A professor writes they will be away ----
nour = db.query(Professor).filter(Professor.email == "nour@test-copy.local").one()
sandbox.write_as(db, f"professor:{nour.id}", "email", "Bonjour, je ne pourrai pas venir demain, je suis malade.", subject="Absence")
db.expire_all()
check("a professor's absence written by email waits for the admin", db.query(ProfessorAbsence).filter(ProfessorAbsence.professor_id == nour.id).count() == 1)
check("…and they were told it was read (caught)", any(row["to"] == "nour@test-copy.local" for row in sandbox.sent(limit=4)))
member = db.query(User).filter(User.role == "staff").one()
sandbox.write_as(db, f"member:{member.id}", "app", "Bonjour, le paiement de Rim est arrivé ?")
check("a team member writes in the application", db.query(__import__("app.models.team_message", fromlist=["TeamMessage"]).TeamMessage).filter_by(person=f"user:{member.id}").count() >= 1)
try:
    sandbox.write_as(db, f"candidate:{lina.id}", "app", "Bonjour")
    wrong = False
except ValueError:
    wrong = True
check("a candidate cannot write in the application (they have no account)", wrong)

# ---- G. The automatic work, now ----
before = len(sandbox.sent(limit=500))
sandbox.run_jobs(wait=True)
added = sandbox.sent(limit=500)[: len(sandbox.sent(limit=500)) - before]
check("running the automatic work now sends what is due (the payment reminder to the one who has not paid)",
      any(row["to"] in ("rim@test-copy.local", "+21629000208") for row in added), [(row["to"], row["subject"]) for row in added][:12])

# ---- H. A new sample centre ----
response = admin.post("/test-copy/fresh")
db.expire_all()
check("the sample centre is made again from today", response.status_code == 303 and db.query(ClassGroup).count() == 5
      and db.query(Candidate).filter(Candidate.full_name == "Nadia Visiteuse").count() == 0 and db.query(ProfessorAbsence).count() == 0)
check("…the admin still signs in", admin.get("/test-copy").status_code == 200)
admin.post("/test-copy/sent/clear")
check("“What it sent” can be emptied", sandbox.sent() == [])

# ---- I. In the real application ----
sandbox.ON = False
check("in the real application the test copy's pages do not exist", admin.get("/test-copy").status_code == 404)
page = admin.get("/system/test-copy").text
check("…its page explains it and starts it", "Test everything without your data" in page and "Start the test copy" in page)
check("…the Control room leads to it", "Test without your data: the test copy" in admin.get("/system/control").text)
started = []


class FakePopen:
    def __init__(self, arguments, **kwargs):
        started.append(arguments)
        self.pid = 4242


real_popen, real_running = __import__("subprocess").Popen, __import__("app.api.test_copy", fromlist=["_running"])._running
import app.api.test_copy as test_copy_api

test_copy_api.subprocess.Popen = FakePopen
test_copy_api._running = lambda port=8010: False
response = admin.post("/system/test-copy/start")
check("…“Start the test copy” runs the launcher, apart from the application", response.status_code == 303 and started
      and started[0][1:3] == ["-m", "app.sandbox_run"], started)
test_copy_api.subprocess.Popen = real_popen
test_copy_api._running = real_running
sandbox.ON = True

db.close()
check.done()
