"""The "Add a program" window (POST /programs/create, POST /programs/similar): a new program is added and the admin told;
one that looks like a program already there is shown with why, then merged into it or added anyway (never with exactly
the same name), and a program added anyway is kept apart: never proposed for merging again (the duplicates scan, the
merge of all, the empty-copy merge, the assistant). Every notification uses fields the table has (the form once failed
with a 500: 'type' is an invalid keyword argument for Notification). COPY of the database; nothing leaves this machine."""
import ast
import json
import pathlib
import testenv
testenv.prepare("program_create")
check = testenv.Checks()

import app.main as main
main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from app.database import SessionLocal
from app.models import Candidate, Notification, Program, Registration, User, UserSession
from app.models.registration import PaymentStatus, RegistrationStatus
from app.services import auth, program_assistant, program_names as pn
from app.services.translation_seed import MORE, SEED

db = SessionLocal()
db.query(UserSession).delete(); db.query(User).delete(); db.commit()
auth._admin_exists = False
auth.create_user(db, email="admin@test.local", name="Test Admin", password="program-create-1", role=auth.ADMIN)
admin = TestClient(main.app, follow_redirects=False)
admin.post("/login", data={"email": "admin@test.local", "password": "program-create-1"})


def similar(name, description=""):
    response = admin.post("/programs/similar", data={"name": name, "description": description})
    return response.json() if response.status_code == 200 else {"status": response.status_code, "text": response.text[:300]}


def where(response):
    from urllib.parse import unquote_plus
    return unquote_plus(response.headers.get("location", ""))


# A. A new program from the form
name = "Underwater Basket Weaving for Robots"
check("A0 nothing in the catalogue looks like it", similar(name, "Weaving baskets under water, taught to robots.").get("alike") == [],
      similar(name))
before = db.query(Program).count()
response = admin.post("/programs/create", data={
    "name": name, "description": "Weaving baskets under water, taught to robots.", "price_online": "0", "price_onsite": "0",
    "total_duration_days": "60", "hours_per_week": "6", "training_hours": "40", "supervision_hours": "8",
    "class_session_time": "Saturday from 9:00 until 13:00", "choice": "new"})
check("A1 the form answers with a redirect, not an error", response.status_code == 303, f"{response.status_code} {response.text[:300]}")
check("A2 it goes back to the programs", response.headers.get("location") == "/programs/all", response.headers.get("location"))
db.expire_all()
made = db.query(Program).filter(Program.name == name).first()
check("A3 the program is saved", made is not None and db.query(Program).count() == before + 1)
check("A4 it waits for approval", made is not None and made.is_approved is False)
check("A5 a price of 0 takes the usual price", made is not None and (made.price_online or 0) > 0 and (made.price_onsite or 0) > 0,
      made and (made.price_online, made.price_onsite))
check("A6 the hours are kept", made is not None and (made.hours_per_week, made.training_hours, made.supervision_hours) == (6, 40, 8))
note = db.query(Notification).filter(Notification.program_id == (made.id if made else None)).first()
check("A7 the admin is told", note is not None and note.category == "PROGRAM_APPROVAL" and note.recipient_role == "admin"
      and not note.is_read, note and (note.category, note.recipient_role, note.is_read))
check("A8 the notice names the program and opens it", note is not None and name in note.message
      and note.action_url == f"/programs/{made.id}", note and (note.message, note.action_url))
listed = admin.get("/admin/api/notifications?unread_only=true")
check("A9 the notice shows among the admin's unread notifications", listed.status_code == 200 and name in listed.text,
      f"{listed.status_code} {listed.text[:300]}")

# B. Exactly the same name: shown, and never added a second time
same = similar("underwater  basket-weaving for ROBOTS!")
first = (same.get("alike") or [{}])[0]
check("B1 the window finds the program with the same name (capitals and signs aside)", first.get("id") == made.id and same.get("same_name") is True, same)
check("B2 and says why", first.get("why") == ["It has exactly the same name."] and first.get("score") == 100, first)
check("B3 it shows what the program already has", first.get("days") == 60 and first.get("online", 0) > 0 and "under water" in first.get("description", ""), first)
refused = admin.post("/programs/create", data={"name": "Underwater basket weaving for robots", "choice": "add"})
db.expire_all()
check("B4 adding it anyway is refused for exactly the same name", refused.status_code == 303 and "exactly this name" in where(refused)
      and db.query(Program).filter(Program.name.ilike("underwater basket weaving for robots")).count() == 1, where(refused))
unasked = admin.post("/programs/create", data={"name": name, "description": ""})
db.expire_all()
check("B5 sent without the window's choice, nothing is added and the admin is told to choose",
      "looks like one you already have" in where(unasked) and db.query(Program).filter(Program.name == name).count() == 1, where(unasked))

# C. A little different: added anyway, kept apart
other = "Underwater Basket Weaving for Robots (Kids)"
close = similar(other)
match = next((item for item in close.get("alike", []) if item["id"] == made.id), None)
check("C1 the window finds the close program", match is not None and close.get("same_name") is False, close)
check("C2 and says why in words", match is not None and "Every word of the shorter name is in the other one." in match["why"], match)
check("C3 with the words both names use", match is not None and {"underwater", "basket", "weaving", "robots"} <= set(match["shared"]), match)
added = admin.post("/programs/create", data={"name": other, "total_duration_days": "30", "choice": "add", "why": "For children  aged 8 to 12"})
db.expire_all()
kid = db.query(Program).filter(Program.name == other).first()
check("C4 adding it anyway adds it", added.status_code == 303 and kid is not None, f"{added.status_code} {where(added)}")
check("C5 and says it will not be proposed for merging again", "not be proposed for merging" in where(added), where(added))
check("C6 both programs remember they are different, with the admin's words",
      kid is not None and pn.are_kept_apart(kid, made) and pn.are_kept_apart(made, kid) and pn.why_kept_apart(made, kid) == "For children aged 8 to 12",
      (kid and kid.kept_apart, made.kept_apart))
told = db.query(Notification).filter(Notification.program_id == (kid.id if kid else None)).first()
check("C7 the admin's notice says it was added although it looks like the other", told is not None and "Added although it looks like" in told.message
      and name in told.message, told and told.message)
again = admin.post("/programs/create", data={"name": other, "choice": "add"})
db.expire_all()
check("C8 the second one, now with exactly the same name as the first, is refused", "exactly this name" in where(again)
      and db.query(Program).filter(Program.name == other).count() == 1, where(again))

# D. The duplicates scan and the merges leave a kept-apart pair alone
stream = admin.get("/programs/fuse-duplicates-stream?threshold=0.75").text
pairs = [json.loads(line[5:]) for line in stream.splitlines() if line.startswith("data:")]
ours = [pair for pair in pairs if {pair.get("source", {}).get("id"), pair.get("target", {}).get("id")} == {made.id, kid.id}]
check("D1 the scan shows the pair as kept apart, with the admin's words", len(ours) == 1 and ours[0]["kept"] is True
      and ours[0]["kept_why"] == "For children aged 8 to 12", ours)
check("D2 every pair of the scan says why it looks alike", pairs and all(pair.get("why") for pair in pairs if "error" not in pair),
      [pair for pair in pairs if not pair.get("why")][:2])
bulk = admin.post("/programs/fuse-duplicates")
db.expire_all()
check("D3 merging every duplicate at once keeps both", bulk.status_code == 200 and db.get(Program, made.id) is not None
      and db.get(Program, kid.id) is not None, bulk.text[:300])
# The empty-copy merge (scheduler): a copy with only a registration, kept apart from the real program, stays.
real = db.query(Program).filter(Program.name.like("Mobile Development%")).first()
# (the copy of the database already has its own "Mobile Flutter", not kept apart)
twin = Program(name="Flutter Mobile", is_approved=True); db.add(twin); db.flush()
someone = Candidate(full_name="Apart Test", email="apart@test.local"); db.add(someone); db.flush()
db.add(Registration(candidate_id=someone.id, program_id=twin.id, program_name="Flutter Mobile", delivery_mode="online", total_amount=390,
                    total_price=390, paid_amount=0, payment_status=PaymentStatus.UNPAID, status=RegistrationStatus.PENDING))
pn.keep_apart(twin, [real]); db.commit()
twin_id = twin.id
twins = pn.merge_twins(db)
db.expire_all()
check("D4 the empty-copy merge leaves a copy the admin kept apart", ("Flutter Mobile", real.name) not in twins
      and db.get(Program, twin_id) is not None, twins)
twin, real = db.get(Program, twin_id), db.get(Program, real.id)
twin.kept_apart = real.kept_apart = None; db.commit()
check("D4b the same copy, once no longer kept apart, is merged (the check above means something)",
      ("Flutter Mobile", real.name) in pn.merge_twins(db))
# The assistant's "this program looks close to …"
complete = program_assistant._complete_programs(db)
base = complete[0] if complete else None
look = Program(name=f"{base.name} for kids", is_approved=False) if base else None
if look is not None:
    db.add(look); db.commit()
    seen = program_assistant.similar_program(db, look)
    pn.keep_apart(look, [base]); db.commit()
    after = program_assistant.similar_program(db, look)
check("D5 the assistant no longer says a kept-apart program looks close", base is not None and seen and seen[0].id == base.id
      and (after is None or after[0].id != base.id), (base and base.name, seen, after))

# E. Merge into it: what was typed fills only what the program is missing
blank = admin.post("/programs/create", data={"name": "Glassblowing Basics", "total_duration_days": "0", "choice": "new"})
db.expire_all()
glass = db.query(Program).filter(Program.name == "Glassblowing Basics").first()
prices = glass and (glass.price_online, glass.price_onsite)
merged = admin.post("/programs/create", data={"name": "Glass blowing basics", "description": "Shaping hot glass by breath.", "total_duration_days": "30",
                                              "hours_per_week": "4", "price_online": "999", "choice": "merge", "into": glass.id if glass else ""})
db.expire_all()
glass = db.get(Program, glass.id) if glass else None
check("E1 merging opens the program with a notice", merged.status_code == 303 and where(merged).startswith(f"/programs/{glass.id}?")
      and "what you typed filled the details" in where(merged), where(merged))
check("E2 the empty details are filled", glass is not None and glass.description == "Shaping hot glass by breath." and glass.total_duration_days == 30
      and glass.hours_per_week == 4, glass and (glass.description, glass.total_duration_days, glass.hours_per_week))
check("E3 a price it already had is not changed", glass is not None and (glass.price_online, glass.price_onsite) == prices)
check("E4 no new program is made", db.query(Program).filter(Program.name.ilike("glass%")).count() == 1)
nothing = admin.post("/programs/create", data={"name": "Glass blowing basics", "description": "Another text.", "choice": "merge", "into": glass.id})
check("E5 merging again with nothing missing says nothing was changed", "nothing was changed" in where(nothing)
      and db.get(Program, glass.id).description == "Shaping hot glass by breath.", where(nothing))
gone = admin.post("/programs/create", data={"name": "Anything", "choice": "merge", "into": "no-such-program"})
check("E6 merging into a program that no longer exists changes nothing", "no longer exists" in where(gone), where(gone))
page = admin.get(f"/programs/{glass.id}")
check("E7 the program page opens after a merge", page.status_code == 200)

# I. While typing: how the empty details are completed, and what merging would do
program_assistant.write_text = lambda *args, **kwargs: None        # no local model here: only the numbers are compared
def autofill(**fields):
    response = admin.post("/programs/autofill", data=fields)
    return {row["key"]: row for row in response.json()["rows"]} if response.status_code == 200 else {"status": response.status_code}
bootcamp = "Ceramics Bootcamp 3 months"
empty = {"name": bootcamp, "description": "", "price_online": "0", "price_onsite": "0", "total_duration_days": "0", "hours_per_week": "0",
         "training_hours": "0", "supervision_hours": "0", "class_session_time": ""}
rows = autofill(**empty)
house = program_assistant.house_values(db)
check("I1 every empty detail has a line, the plan too", set(rows) == {"price_online", "price_onsite", "total_duration_days", "hours_per_week",
      "training_hours", "supervision_hours", "class_session_time", "description", "curriculum"}, rows)
check("I2 the prices: your usual price, set at once", rows.get("price_online", {}).get("when") == "now"
      and rows["price_online"]["how"] == "Your usual price: the one most of your programs have", rows.get("price_online"))
check("I3 the duration comes from the name", rows.get("total_duration_days", {}).get("value") == "90 days"
      and rows["total_duration_days"]["how"] == "From the name" and rows["total_duration_days"]["detail"] == "“3 months”", rows.get("total_duration_days"))
hours = rows.get("hours_per_week", {})
check("I4 the hours: what most complete programs have, with how many", ("hours_per_week" in house and hours.get("value") == str(house["hours_per_week"]["value"])
      and hours.get("detail") == f"{house['hours_per_week']['count']} of {house['hours_per_week']['of']}" and hours.get("when") == "confirm")
      or ("hours_per_week" not in house and hours.get("when") == "empty"), (hours, house.get("hours_per_week")))
check("I5 the description and the plan are written by the assistant, for the admin to confirm",
      rows.get("description", {}).get("how") == "Written by the assistant from the name" and "levels ×" in rows.get("curriculum", {}).get("value", "")
      and rows["curriculum"]["when"] == "confirm", (rows.get("description"), rows.get("curriculum")))
mine = autofill(**{**empty, "hours_per_week": "5", "description": "Clay, wheels and kilns.", "price_online": "200"})
check("I6 what the admin types has no line: it is theirs", not {"hours_per_week", "description", "price_online"} & set(mine)
      and "price_onsite" in mine, sorted(mine))
# (the copy of the database may hold a program like it: then it is added anyway, as the admin would)
blank = admin.post("/programs/create", data={**empty, "hours_per_week": "", "training_hours": "",
                                             "choice": "add" if similar(bootcamp).get("alike") else "new"})
db.expire_all()
pot = db.query(Program).filter(Program.name == bootcamp).first()
check("I7 a number field left blank is not an error", blank.status_code == 303 and pot is not None, f"{blank.status_code} {where(blank)} {blank.text[:200]}")
online = float(rows["price_online"]["value"].replace(" DT", ""))
check("I8 the price shown is the price the program got", pot is not None and pot.price_online == online, (pot and pot.price_online, online))
from app.models.program_proposal import ProgramProposal
proposal = program_assistant.request(db, pot)
program_assistant.prepare(db, proposal)
db.expire_all()
proposal = db.get(ProgramProposal, proposal.id)
proposed = json.loads(proposal.data or "{}")
check("I9 the assistant then proposes what the window showed", proposed.get("total_duration_days") == 90
      and all(str(proposed.get(key)) == rows[key]["value"] for key in ("hours_per_week", "training_hours", "supervision_hours", "class_session_time")
              if rows[key]["when"] == "confirm"), (proposed, {key: rows[key]["value"] for key in rows}))
merging = similar("Glass blowing basics", "")
check("I10 only the name typed: merging just opens the program", merging["alike"] and merging["alike"][0]["merge"] == [], merging["alike"][:1])
merging = admin.post("/programs/similar", data={"name": "Glass blowing basics", "total_duration_days": "45", "training_hours": "20",
                                                "description": "Another text."}).json()
plan = {row["key"]: row for row in merging["alike"][0]["merge"]}
check("I11 merging says what it keeps and what the admin's words fill", plan.get("total_duration_days", {}).get("state") == "keeps"
      and plan["total_duration_days"]["value"] == "30 days" and plan.get("training_hours", {}).get("state") == "fills"
      and plan["training_hours"]["value"] == "20" and plan.get("description", {}).get("state") == "keeps", plan)

# F. Exactly the same name, in every script
check("F1 accents, capitals and signs do not make a name different", pn.folded("Développement Web !") == pn.folded("developpement   web"))
check("F2 two different Arabic names are not the same", pn.folded("برمجة بايثون") and pn.folded("برمجة بايثون") != pn.folded("تصميم جرافيك"))
check("F3 a word more is a different name", pn.folded("Python") != pn.folded("Python for kids"))

# G. The window on the page, and its words in French and Arabic
listing = admin.get("/programs/all").text
check("G1 the programs page has the window that looks before adding", 'id="addAlike"' in listing and "/programs/similar" in listing
      and 'name="choice"' in listing)
said = ["This looks like a program you already have", "Merge it into that program, or add it anyway if it is a different training.",
        "A program already has exactly this name. Merge into it, or change the name so it says how the new one differs.",
        "What makes the new one different?", "For example: for children", "Words in both names",
        "Adding it anyway keeps them apart: they are never proposed for merging again.", "Add it anyway", "Merge into it", "Open it",
        "Looking for programs like it…", "Merging…", "Waiting for approval", "You said they are different trainings.", "Kept apart by you",
        "It has exactly the same name.", "Every word of the shorter name is in the other one.", "The two names share most of their words.",
        "The two names mean nearly the same.", "Their descriptions say nearly the same.", "alike", "optional",
        "The program was added. It will not be proposed for merging with the programs it looks like.",
        "Merged: what you typed filled the details this program was missing.",
        "Merged: this program already had every detail you typed, so nothing was changed.",
        "The program to merge into no longer exists. Nothing was changed.", "Give the program a name.",
        "This program looks like one you already have. Open “Add a program” again: it shows which one and why, and lets you merge or add it anyway.",
        "A program already has exactly this name. Give the new one a name that says how it differs, or merge it into the one you have.",
        "Only the name is needed: below, you see how the rest is completed. A picture is looked up on the web.",
        "How the empty details are completed",
        "A detail you leave empty gets what is shown here. The prices are set at once; the rest is proposed to you, and you confirm it.",
        "The assistant is not answering right now: the description and the plan are written once it runs.",
        "You typed only the name: merging just opens it.", "Merging into it", "yours fills it", "it keeps its own",
        "Set at once", "You confirm it", "Stays empty", "Your usual price: the one most of your programs have",
        "The starting price: no program has a price yet", "From the name", "What most of your complete programs have",
        "Nothing to copy it from yet: write it here, or later on its page", "Written by the assistant from the name",
        "Written by the assistant, in the shape of", "levels", "Online price, a month (DT", "On-site price, a month (DT",
        "Duration (days", "Hours per week", "Training hours", "Supervision hours", "Session time", "Description", "Week-by-week plan"]
missing = [text for text in said if not ((SEED.get(text) or MORE.get(text)) and all(SEED.get(text) or MORE.get(text)))]
check("G2 every new text has its French and Arabic", not missing, missing)

# H. Every Notification(...) in the application uses real fields
fields = {attribute.key for attribute in inspect(Notification).attrs}
wrong = []
for path in pathlib.Path(testenv.PROJECT, "app").rglob("*.py"):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", None)) == "Notification":
            wrong += [f"{path.relative_to(testenv.PROJECT)}:{node.lineno} {k.arg}" for k in node.keywords if k.arg and k.arg not in fields]
check("H1 no notification is written with a field the table does not have", not wrong, ", ".join(wrong))

db.close()
check.done()
