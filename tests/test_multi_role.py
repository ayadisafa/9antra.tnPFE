"""One person, more than one role: a professor also given parts of the application (as a team member is), a professor
who is also an admin, a team member or an admin who also teaches; what each one opens, sees in the menu, and what
Yasmine and the guide do for them; taking the professor away keeps the other roles. And the rating QR code of the last
session, sent from the class's page. Runs on a COPY; email is a fake, nothing leaves this machine."""
from datetime import date, datetime, time as dtime, timedelta
from urllib.parse import unquote_plus

import testenv

testenv.prepare("multi_role")
check = testenv.Checks()

import app.main as main

main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import Candidate, ClassGroup, ClassStatus, Professor, Program, Registration, User, UserSession
from app.models.after_session import SessionRating
from app.models.classsession import ClassSession
from app.models.registration import PaymentStatus, RegistrationStatus
from app.services import (abilities, access, after_sessions, auth, email_threads as et, howto, navigate, orchestrator, page_pdf_links,
                          professor_assistant, professor_removal, system_actions)

mails = []


def fake_attempt(recipient, subject, text, html, message_id, in_reply_to, references, files=None, inline=None):
    mails.append({"to": recipient, "subject": subject, "text": text, "html": html, "files": list(files or []), "inline": list(inline or [])})
    return None, False


et._attempt = fake_attempt
et.smtp_configured = lambda: True
PAGE = {"accept": "text/html"}


def where(response):
    return unquote_plus(response.headers.get("location", ""))


def signed_in(email, password):
    client = TestClient(main.app, follow_redirects=False)
    response = client.post("/login", data={"email": email, "password": password})
    assert response.status_code == 303, response.text[:300]
    return client


def opens(client, path):
    return client.get(path, headers=PAGE).status_code == 200


def current(user_id):
    """The signed-in person as the gate makes them."""
    row = db.get(User, user_id)
    db.refresh(row)
    return auth.CurrentUser(id=row.id, name=row.name, email=row.email, role=row.role, professor_id=row.professor_id,
                            permissions=auth.access_of(row))


db = SessionLocal()
db.query(UserSession).delete()
db.query(User).delete()
db.commit()
auth._admin_exists = False
PASSWORD = "multi-role-1"
auth.create_user(db, email="admin@test.local", name="Safa Admin", password=PASSWORD, role=auth.ADMIN)
admin = signed_in("admin@test.local", PASSWORD)

program = Program(name="MR Python", total_duration_days=30, price_online=390.0, price_onsite=390.0, is_approved=True)
karim_p = Professor(name="Karim Only", email="karim.only@example.com")
lina_p = Professor(name="Lina Both", email="lina.both@example.com")
rami_p = Professor(name="Rami Free", email="rami.free@example.com")
sami_p = Professor(name="Sami Admin", email="sami.admin@example.com")
nada_p = Professor(name="Nada New", email="nada.new@example.com")
hedi_p = Professor(name="Hedi New", email="hedi.new@example.com")
db.add_all([program, karim_p, lina_p, rami_p, sami_p, nada_p, hedi_p])
db.flush()
today = date.today()
lina_class = ClassGroup(name="MR-LINA", program_id=program.id, professor_id=lina_p.id, professor_name=lina_p.name, status=ClassStatus.ONGOING,
                        start_date=datetime.combine(today - timedelta(days=7), dtime(8, 0)), total_weeks=4, start_time=dtime(8, 0),
                        end_time=dtime(10, 0), days_of_week="sat")
karim_class = ClassGroup(name="MR-KARIM", program_id=program.id, professor_id=karim_p.id, professor_name=karim_p.name, status=ClassStatus.NOT_STARTED,
                         start_date=datetime.combine(today + timedelta(days=7), dtime(8, 0)), total_weeks=4, start_time=dtime(8, 0),
                         end_time=dtime(10, 0), days_of_week="sat")
db.add_all([lina_class, karim_class])
db.flush()
db.add_all([ClassSession(class_group_id=lina_class.id, week_number=1, session_date=today - timedelta(days=7), start_time=dtime(8, 0),
                         end_time=dtime(10, 0), topic="Les listes"),
            ClassSession(class_group_id=lina_class.id, week_number=2, session_date=today - timedelta(days=1), start_time=dtime(8, 0),
                         end_time=dtime(10, 0), topic="Les tuples"),
            ClassSession(class_group_id=lina_class.id, week_number=3, session_date=today + timedelta(days=6), start_time=dtime(8, 0),
                         end_time=dtime(10, 0), topic="Les dictionnaires"),
            ClassSession(class_group_id=karim_class.id, week_number=1, session_date=today + timedelta(days=7), start_time=dtime(8, 0),
                         end_time=dtime(10, 0), topic="Bienvenue")])
student = Candidate(full_name="Yasmine Student", email="yasmine.student@example.com")
db.add(student)
db.flush()
registration = Registration(candidate_id=student.id, program_id=program.id, program_name=program.name, delivery_mode="online", total_amount=390.0,
                            total_price=390.0, paid_amount=390.0, payment_status=PaymentStatus.PAID, status=RegistrationStatus.ASSIGNED,
                            class_group_id=lina_class.id)
db.add(registration)
db.commit()

karim = auth.create_user(db, email="karim@test.local", name="Karim Only", password=PASSWORD, role=auth.PROFESSOR, professor_id=karim_p.id)
lina = auth.create_user(db, email="lina@test.local", name="Lina Both", password=PASSWORD, role=auth.PROFESSOR, professor_id=lina_p.id)
salma = auth.create_user(db, email="salma@test.local", name="Salma Team", password=PASSWORD, role=auth.STAFF)
salma.permissions = access.dump({"candidates": "view"})
db.commit()

# ---- A. A professor given parts, through the table "who can do what" ----
check("a professor with nothing more is only a professor", auth.access_of(karim) is None and current(karim.id).roles == ("Professor",))
answer = admin.post(f"/settings/team/{lina.id}/cell", data={"part": "candidates", "level": "view"}).json()
answer2 = admin.post(f"/settings/team/{lina.id}/cell", data={"part": "inbox", "level": "edit"}).json()
check("the table's cells now work on a professor's row too", answer == {"ok": True, "level": "view"} and answer2["level"] == "edit", answer)
me = current(lina.id)
check("…she is a professor and a team member", me.roles == ("Professor", "Team member") and me.has_parts and me.teaches and me.home == "/teacher")
page = admin.get("/settings/team").text
check("the team page shows her two roles, her cells and her own space", f'data-user="{lina.id}" data-part="candidates"' in page
      and "+ their own space" in page and "Their own space as a professor:" in page and "What else they may see and do, besides their own space" in page)

lina_client = signed_in("lina@test.local", PASSWORD)
karim_client = signed_in("karim@test.local", PASSWORD)
check("she still opens her own space and her class's presence sheet", opens(lina_client, "/teacher")
      and opens(lina_client, f"/classes/{lina_class.id}/attendance"))
check("…and now the parts given: Candidates (to look) and the Inbox", opens(lina_client, "/candidate/all") and opens(lina_client, "/inbox"))
refused = lina_client.post("/candidate/create", data={"full_name": "X", "email": "x@example.com"}, headers={"referer": "/candidate/all"})
check("…looking only: a change in Candidates is refused, with why", refused.status_code == 303 and "but not change it" in where(refused), where(refused))
check("…nothing that was not given (Payments, Settings, the team)", not opens(lina_client, "/payments") and not opens(lina_client, "/settings")
      and not opens(lina_client, "/settings/team"))
check("a professor with nothing more keeps only their space", opens(karim_client, "/teacher") and not opens(karim_client, "/candidate/all")
      and not opens(karim_client, "/inbox"))
check("…and never another professor's class", not opens(lina_client, f"/classes/{karim_class.id}/attendance"))

menu = lina_client.get("/teacher", headers=PAGE).text
check("her menu: her own space, then “Also given to you” with the parts", "My classes" in menu and "Also given to you" in menu
      and 'href="/candidate/all"' in menu and 'href="/inbox"' in menu and 'href="/payments"' not in menu)
check("…her chip says both roles; the search is there for her", "<span>Professor</span> · <span>Team member</span>" in menu and 'id="find-form"' in menu)
plain = karim_client.get("/teacher", headers=PAGE).text
check("a professor with nothing more has no such section, no search", "Also given to you" not in plain and 'id="find-form"' not in plain)
account = lina_client.get("/account", headers=PAGE).text
check("her account page says she holds more than one role", "You hold more than one role:" in account and "Also given to you" in account)

# ---- B. Yasmine, the guide, the links follow what she holds ----
check("Yasmine opens the pages she may open", navigate.may_open(db, me, "/candidate/all") and navigate.may_open(db, me, "/teacher")
      and not navigate.may_open(db, me, "/payments"))
check("…for a professor with nothing more, their space only", navigate.may_open(db, current(karim.id), "/teacher")
      and not navigate.may_open(db, current(karim.id), "/candidate/all"))
check("the team's abilities and the guide's tasks of her parts", abilities._for(me, "staff") and not abilities._for(current(karim.id), "staff")
      and howto._may(me, (howto.ADMIN, howto.STAFF), "candidates") and not howto._may(me, (howto.ADMIN, howto.STAFF), "payments")
      and not howto._may(current(karim.id), (howto.ADMIN, howto.STAFF), "candidates"))
check("changing the system stays closed without Settings", not system_actions.may(me) and not system_actions.may(current(karim.id)))
check("the reports of a page she may open", page_pdf_links.more_for("/candidate/all", me) and not page_pdf_links.more_for("/candidate/all", current(karim.id)))
said = professor_assistant.answer(db, "qui n'a pas payé ?", user=current(karim.id), lang="fr")["reply"]
check("a professor with nothing more is told payments stay with the admin", "admin" in said.lower() or "administrat" in said.lower(), said[:200])
said = professor_assistant.answer(db, "how do I record a payment?", user=me, lang="en")
check("…one given parts is guided instead of refused", "stay with the admin" not in said["reply"], said["reply"][:200])
check("her assistant is her professor's one until the whole assistant is given", orchestrator._role(me) == "professor")
admin.post(f"/settings/team/{lina.id}/cell", data={"part": "assistant", "level": "view"})
me = current(lina.id)
check("…given the assistant, she asks as the team does", orchestrator._role(me) == "staff"
      and 'data-ask-url="/assistant/chat"' in lina_client.get("/teacher", headers=PAGE).text)
check("…“my classes” still goes to her own agent", orchestrator.route("quelles sont mes classes ?", me)["agent"]["key"] == "professor"
      and orchestrator.route("combien de candidats avons-nous ?", me)["agent"]["key"] != "professor")
check("“my next session” is read as one's own teaching", professor_assistant.about_my_teaching("When is my next session?")
      and professor_assistant.about_my_teaching("wa9tech el 9smi ta3i ?") and not professor_assistant.about_my_teaching("How many candidates?"))

# ---- C. A professor who is also an admin, and back ----
response = admin.post(f"/settings/team/{lina.id}/role", data={"role": "admin"})
db.expire_all()
row = db.get(User, lina.id)
check("a professor made an admin too keeps her classes", row.role == auth.ADMIN and row.professor_id == lina_p.id
      and "They keep their classes." in where(response), where(response))
admin_menu = lina_client.get("/", headers=PAGE).text
check("…her menu: the admin's, with “My teaching”", "My teaching" in admin_menu and 'href="/teacher/space"' in admin_menu
      and "<span>Admin</span> · <span>Professor</span>" in admin_menu)
check("…her own classes open as before", opens(lina_client, "/teacher") and opens(lina_client, f"/teacher/classes/{lina_class.id}/link"))
check("…and as an admin, every class's link page", opens(lina_client, f"/teacher/classes/{karim_class.id}/link"))
check("…“my classes” goes to her professor's agent", orchestrator.route("quelles sont mes classes ?", current(lina.id))["agent"]["key"] == "professor")
response = admin.post(f"/settings/team/{lina.id}/role", data={"role": "staff"})
db.expire_all()
row = db.get(User, lina.id)
check("no longer an admin: back to a professor, her parts kept", row.role == auth.PROFESSOR and row.professor_id == lina_p.id
      and access.clean(row.permissions)["inbox"] == "edit", where(response))

# ---- D. A team member who also teaches ----
response = admin.post(f"/settings/team/{salma.id}/teaches", data={"professor_id": rami_p.id})
db.expire_all()
row = db.get(User, salma.id)
check("a team member linked to a professor: a professor given parts", row.professor_id == rami_p.id and row.role == auth.PROFESSOR
      and access.clean(row.permissions)["candidates"] == "view" and "also teaches as Rami Free" in where(response), where(response))
salma_client = signed_in("salma@test.local", PASSWORD)
check("…she opens her new space and keeps what she had", opens(salma_client, "/teacher") and opens(salma_client, "/candidate/all"))
taken = admin.post(f"/settings/team/{salma.id}/teaches", data={"professor_id": karim_p.id})
check("a professor who has an account already cannot be taken", "already has an account" in where(taken))
alone = admin.post(f"/settings/team/{karim.id}/teaches", data={"professor_id": ""})
db.expire_all()
check("only a professor: unlinking would leave nothing, refused", "would have nothing left" in where(alone) and db.get(User, karim.id).professor_id == karim_p.id)
admin.post(f"/settings/team/{salma.id}/teaches", data={"professor_id": ""})
db.expire_all()
row = db.get(User, salma.id)
check("unlinked: a team member again, her parts kept", row.professor_id is None and row.role == auth.STAFF and access.clean(row.permissions)["candidates"] == "view")
response = admin.post(f"/settings/team/{db.query(User).filter(User.email == 'admin@test.local').one().id}/teaches", data={"professor_id": sami_p.id})
db.expire_all()
check("the admin can link their own account: an admin who teaches", db.query(User).filter(User.email == "admin@test.local").one().professor_id == sami_p.id)

# ---- E. Adding someone with more than one role ----
admin.post("/settings/team/add", data={"name": "Nada New", "email": "nada@test.local", "password": PASSWORD, "role": "professor",
                                       "professor_id": nada_p.id, "also_parts": "1", "perm_payments": "view"})
admin.post("/settings/team/add", data={"name": "Hedi New", "email": "hedi@test.local", "password": PASSWORD, "role": "staff",
                                       "teaches_id": hedi_p.id, "perm_classes": "edit"})
admin.post("/settings/team/add", data={"name": "Walid Prof", "email": "walid@test.local", "password": PASSWORD, "role": "professor",
                                       "professor_id": karim_p.id})
db.expire_all()
nada = db.query(User).filter(User.email == "nada@test.local").one()
hedi = db.query(User).filter(User.email == "hedi@test.local").one()
check("added as a professor with parts", nada.role == auth.PROFESSOR and nada.professor_id == nada_p.id and access.clean(nada.permissions)["payments"] == "view")
check("added as a team member who teaches", hedi.role == auth.PROFESSOR and hedi.professor_id == hedi_p.id and access.clean(hedi.permissions)["classes"] == "edit")
check("…a professor with an account already is not given a second one", db.query(User).filter(User.email == "walid@test.local").first() is None)
add_form = admin.get("/settings/team").text
check("the add form offers both: parts for a professor, “They also teach”", 'name="also_parts"' in add_form and 'name="teaches_id"' in add_form)

# ---- F. The professor taken away: the other roles stay ----
response = admin.post(f"/classes/professors/{lina_p.id}/access/remove")
db.expire_all()
row = db.get(User, lina.id)
check("removing her professor's access keeps her account and her parts", row is not None and row.professor_id is None and row.role == auth.STAFF
      and access.clean(row.permissions)["inbox"] == "edit" and "their other roles stay" in where(response), where(response))
admin.post(f"/classes/professors/{karim_p.id}/access/remove")
db.expire_all()
check("…an account that was only a professor's goes, as before", db.query(User).filter(User.email == "karim@test.local").first() is None)
professor_removal.remove(db, db.get(Professor, sami_p.id), who="test")
db.expire_all()
me_admin = db.query(User).filter(User.email == "admin@test.local").one()
check("the professor removed: the admin who taught stays an admin", me_admin.role == auth.ADMIN and me_admin.professor_id is None)
listing = admin.get("/professors").text
check("the Professors page shows other roles and where to change them", "Give them more roles" in listing or "Change their roles" in listing)

# ---- G. The rating QR code of the last session, from the class's page ----
mails.clear()
page = admin.get(f"/classes/{lina_class.id}").text
check("the class's page has the button", f'action="/classes/{lina_class.id}/session-qr"' in page
      and "Send the rating QR code of the last session now" in page)
response = admin.post(f"/classes/{lina_class.id}/session-qr")
db.expire_all()
rating = db.query(SessionRating).filter(SessionRating.registration_id == registration.id).one()
mine = [mail for mail in mails if mail["to"] == student.email]
check("it went at once, even with the automatic card off: the QR code and the link", len(mine) == 1 and f"/rate/{rating.token}" in mine[0]["text"]
      and mine[0]["inline"] and "went to 1 candidates" in where(response), where(response))
session = db.get(ClassSession, rating.session_id)
check("…for the last session that took place (yesterday's), not the coming one", session.session_date == today - timedelta(days=1))
admin.post(f"/classes/{lina_class.id}/session-qr")
check("…each press sends again (to rehearse, then show it)", len([mail for mail in mails if mail["to"] == student.email]) == 2
      and db.query(SessionRating).filter(SessionRating.registration_id == registration.id).count() == 1)
response = admin.post(f"/classes/{karim_class.id}/session-qr")
check("a class whose sessions are all to come: told why", "No session of this class has ended yet" in where(response), where(response))
visitor = TestClient(main.app, follow_redirects=False)
check("the candidate's link opens the stars", visitor.get(f"/rate/{rating.token}").status_code == 200)

# ---- H. In French and Arabic, by hand ----
from app.services.translation_seed import MORE

check("in French and Arabic", tuple(MORE["Also given to you"]) == ("Aussi ouvert pour vous", "مفتوح لك أيضا")
      and "Send the rating QR code of the last session now" in MORE and "They also teach:" in MORE)

check.done()
