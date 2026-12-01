"""A program just added gets, by itself, its level check (written and checked when the hand-written questions do not
cover its subject) and its agent's lesson about the subject (for the team only); the admin is told once both are ready.
The cloud model is faked: nothing leaves this computer. Runs on a COPY."""
import json
import re
from datetime import datetime, timedelta

import testenv

testenv.prepare("program_setup")
check = testenv.Checks()

import app.main as main

main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import Notification, Program, User, UserSession
from app.services import auth, cloud_model, level_check, program_agents, program_setup

# ----- the fake model: writes 12 questions; its second reading misses one on purpose -----
WRITTEN = []
for step in (1, 2, 3):
    for n in range(4):
        WRITTEN.append({"step": step, "question": f"UX question {step}.{n} : que fait un wireframe {step}{n} ?",
                        "right": f"Bonne réponse {step}{n}", "wrong": [f"Faux A {step}{n}", f"Faux B {step}{n}", f"Faux C {step}{n}"]})
WRITTEN[1]["wrong"] = ["Bonne réponse 11", "Faux B 11", "Faux C 11"]           # two identical options: cannot be marked
WRITTEN[5]["wrong"] = ["Toutes les réponses", "Faux B 21", "Faux C 21"]       # "all of the above": refused
TRAP = WRITTEN[9]["question"]                                                 # the second reading gets this one wrong
RIGHT = {item["question"]: item["right"] for item in WRITTEN}
mode = {"write": "good", "search": "good", "calls": []}


def fake_generate(contents, *, system=None, tools=None, schema=None, temperature=0.2, models=None, local=True, as_json=False):
    mode["calls"].append(system)
    if system == program_setup.WRITE:
        if mode["write"] == "bad":
            return {"role": "model", "parts": [{"text": "désolé"}]}
        return {"role": "model", "parts": [{"text": json.dumps({"questions": WRITTEN})}]}
    if system == program_setup.CHECK:
        text = contents[0]["parts"][0]["text"]
        answers = []
        for block in text.split("\n\n"):
            lines = block.splitlines()
            number, question = lines[0].split(". ", 1)
            options = {line.strip()[0]: line.strip()[3:] for line in lines[1:]}
            letter = next(key for key, value in options.items() if value == RIGHT[question])
            if question == TRAP:
                letter = next(key for key in options if key != letter)
            answers.append({"n": int(number), "letter": letter})
        return {"role": "model", "parts": [{"text": json.dumps({"answers": answers})}]}
    return None


def fake_search(query):
    mode["calls"].append("search:" + query)
    if mode["search"] == "bad":
        return None
    return {"text": "Le UX design apprend la recherche utilisateur, les wireframes et les prototypes avec Figma ; il mène aux métiers "
                    "de UX designer et de product designer.", "sources": [{"title": "Le métier de UX designer", "url": "https://example.com/ux", "site": "example.com"}]}


cloud_model.available = lambda: True
cloud_model.generate = fake_generate
cloud_model.search = fake_search

db = SessionLocal()
db.query(UserSession).delete()
db.query(User).delete()
db.commit()
auth._admin_exists = False
auth.create_user(db, email="admin@test.local", name="Safa Admin", password="setup-test-12", role=auth.ADMIN)
admin = TestClient(main.app, follow_redirects=False)
admin.post("/login", data={"email": "admin@test.local", "password": "setup-test-12"})
db.query(program_setup.ProgramSetup).delete()
db.commit()

# ======================================================================
# A. The programs that existed: covered by the hand-written questions, nobody told
# ======================================================================
existing = db.query(Program).count()
program_setup.queue_missing(db)
rows = db.query(program_setup.ProgramSetup).all()
check("every program has its row", len(rows) == existing and existing > 0, (len(rows), existing))
check("the programs that existed are not announced", all(row.told_at is not None for row in rows))
python = next((program for program in db.query(Program).all() if program_setup.subject_of(program) == "python"), None)
if python is not None:
    check("a subject the hand-written questions cover: those questions", program_setup.of(db, python).level_state == "bank"
          and len(program_setup.questions_for(db, python, python.name)) >= 6)
for row in rows:                                         # the existing ones are done: only the new program works below
    row.agent_state, row.agent_tries = "failed", program_setup.TRIES
db.commit()

# ======================================================================
# B. A new program of another subject
# ======================================================================
ux = Program(name="UX Design")
db.add(ux)
db.commit()
check("a subject no hand-written questions cover", program_setup.subject_of(ux) is None)
program_setup.queue_missing(db)
row = program_setup.of(db, ux)
check("a new program is queued: its level check and its agent", row is not None and row.level_state == "queued"
      and row.agent_state == "queued" and row.told_at is None)
check("before it is written, its level check asks experience, goal and topics only",
      not [item for item in level_check.build_form(db, ux, ux.name, "seed") if item["type"] == "check"])

cloud_model.available = lambda: False
check("without the model, nothing moves", program_setup.work_one(db) is False and program_setup.of(db, ux).level_state == "queued")
cloud_model.available = lambda: True

check("one piece per pass: its level check first", program_setup.work_one(db) is True)
db.refresh(row)
kept = json.loads(row.level_questions or "[]")
questions = [item["question"] for item in kept]
check("written, then read a second time without the answers", program_setup.WRITE in mode["calls"] and program_setup.CHECK in mode["calls"])
check("kept: only the questions the second reading got right", row.level_state == "ready" and TRAP not in questions)
check("...never one with two identical choices or “all of the above”", WRITTEN[1]["question"] not in questions and WRITTEN[5]["question"] not in questions)
check("...three per step at most, two at least", all(2 <= sum(1 for item in kept if item["step"] == step) <= 3 for step in (1, 2, 3)), kept)
check("...the right answer first", all(item["options"][0] == RIGHT[item["question"]] for item in kept))
form = level_check.build_form(db, ux, ux.name, "candidate-1")
checks = [item for item in form if item["type"] == "check"]
check("a candidate's level check asks them, choices mixed, the right one known",
      len(checks) == len(kept) and all(item["options"][item["correct_answer"]] == RIGHT[item["question"]] for item in checks))
check("not announced yet: its agent has not learnt", db.query(Notification).filter(Notification.category == "PROGRAM").count() == 0)

check("then its agent's lesson", program_setup.work_one(db) is True)
db.refresh(row)
check("its agent read about the subject on the web, with its sources", row.agent_state == "ready" and "Figma" in (row.agent_notes or "")
      and "example.com/ux" in (row.agent_sources or ""))
check("...only words about the program went to the search", any(call.startswith("search:") and "UX Design" in call for call in mode["calls"]))
note = db.query(Notification).filter(Notification.category == "PROGRAM").all()
check("the admin is told once both are ready", len(note) == 1 and note[0].title == "UX Design: its level check and its agent are ready"
      and f"has {len(kept)} questions, written and checked" in note[0].message and note[0].action_url == f"/programs/{ux.id}#level-agent",
      [(item.title, item.message) for item in note])
check("nothing more to do", program_setup.work_one(db) is False)

described = program_agents.describe(db, ux)
check("its agent says what it read", "What its subject covers, read on the web" in described["reads"], described["reads"])
said = program_agents.answer(db, ux, "Quels outils comme Figma et quels métiers pour le UX design ?", for_team=True)
check("asked by the team, its agent uses what it read", said is not None and "Figma" in said["reply"], said)
check("asked by a candidate (an email), never", program_agents.answer(db, ux, "Quels outils comme Figma et quels métiers pour le UX design ?") is None)

# ======================================================================
# C. The program's page, and starting over
# ======================================================================
page = admin.get(f"/programs/{ux.id}").text
check("the program's page: its level check and its agent", "Its level check and its agent" in page and kept[0]["question"] in page
      and "Write them again" in page and "Learn again" in page and "Le métier de UX designer" in page)
mode["calls"].clear()
response = admin.post(f"/programs/{ux.id}/level-check/write")
db.expire_all()
check("“Write them again”: written and checked again at once", response.status_code == 303 and program_setup.WRITE in mode["calls"]
      and program_setup.of(db, ux).level_state == "ready", response.headers.get("location"))
check("...without telling the admin a second time", db.query(Notification).filter(Notification.category == "PROGRAM").count() == 1)
mode["calls"].clear()
response = admin.post(f"/programs/{ux.id}/agent/learn")
check("“Learn again”: read again", response.status_code == 303 and any(call.startswith("search:") for call in mode["calls"]))
if python is not None:
    page = admin.get(f"/programs/{python.id}").text
    check("a program with hand-written questions says so, without “Write them again”", "written by hand for its subject" in page
          and "Write them again" not in page)

# ======================================================================
# D. When the model gives nothing usable
# ======================================================================
mode["write"], mode["search"] = "bad", "bad"
cyber_like = Program(name="Design graphique")
db.add(cyber_like)
db.commit()
program_setup.queue_missing(db)
program_setup.work_one(db)
other = program_setup.of(db, cyber_like)
check("nothing usable: failed, its level check stays on experience, goal and topics", other.level_state == "failed" and other.level_tries == 1
      and not program_setup.questions_for(db, cyber_like, cyber_like.name))
check("...not tried again at once", program_setup.work_one(db) is True and program_setup.of(db, cyber_like).agent_state == "failed"
      and program_setup.of(db, cyber_like).level_tries == 1)
later = datetime.utcnow() + timedelta(hours=7)
program_setup.work_one(db, now=later)
program_setup.work_one(db, now=later + timedelta(hours=7))
program_setup.work_one(db, now=later + timedelta(hours=14))
program_setup.work_one(db, now=later + timedelta(hours=21))
db.expire_all()
other = program_setup.of(db, cyber_like)
check("tried again some hours later, three times at most", other.level_tries == program_setup.TRIES and other.agent_tries == program_setup.TRIES,
      (other.level_tries, other.agent_tries))
told = db.query(Notification).filter(Notification.category == "PROGRAM", Notification.program_id == cyber_like.id).first()
check("then the admin is told what it has", told is not None and "experience, goal and topics only" in told.message
      and "the web could not be read" in told.message, told and told.message)

db.close()
check.done()
