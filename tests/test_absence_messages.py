"""A professor writes that they will be away (email, WhatsApp, SMS, a message in the application): the absence is read in
their words (French, English, Tunisian, Arabic), waits for the admin with who could replace them, is decided from the
conversation or the Professors page, the days can be corrected, a missing day is asked for, "finalement je serai là"
takes it back, and a refusal is answered by message. And what professors see about the candidates of their classes:
"My candidates", each candidate's file, the course page and the presence sheet, Yasmine, all following what the admin
opened (for every professor, or one by one). Runs on a COPY; email and WhatsApp are fakes, nothing leaves this machine."""
import json
from datetime import date, datetime, time as dtime, timedelta
from urllib.parse import unquote_plus

import testenv

testenv.prepare("absence_messages")
check = testenv.Checks()

import app.main as main

main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import Candidate, ClassGroup, ClassStatus, Professor, Program, Registration, User, UserSession
from app.models.classsession import ClassSession
from app.models.notification import Notification
from app.models.professor_absence import ProfessorAbsence
from app.models.quiz import Quiz
from app.models.registration import PaymentStatus, RegistrationStatus
from app.models.team_message import TeamMessage
from app.services import (absence_messages, absences, auth, dynamic_words, email_threads as et, professor_assistant, professor_sees,
                          team_messages)
from app.services.replacements import SessionReplacement
from app.services.schedule_utils import local_now
from app.services.settings_service import get_settings

mails = []


def fake_attempt(recipient, subject, text, html, message_id, in_reply_to, references, files=None, inline=None):
    mails.append({"to": recipient, "subject": subject, "text": text})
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


db = SessionLocal()
db.query(UserSession).delete()
db.query(User).delete()
db.query(ProfessorAbsence).delete()
db.query(TeamMessage).delete()
db.commit()
auth._admin_exists = False
PASSWORD = "absence-msg-1"
auth.create_user(db, email="admin@test.local", name="Safa Admin", password=PASSWORD, role=auth.ADMIN)
admin = signed_in("admin@test.local", PASSWORD)
settings = get_settings(db)
settings.absence_decision = "nobody"           # from the space: accepted alone when someone is free; from a message: always waits
settings.professor_sees = None
db.commit()

today = local_now().date()
program = Program(name="AM Python", total_duration_days=30, price_online=390.0, price_onsite=390.0, is_approved=True)
karim = Professor(name="Karim Absent", email="karim.absent@example.com", phone="+216 22 111 222", specialties="AM Python")
sonia = Professor(name="Sonia Free", email="sonia.free@example.com", specialties="AM Python")
other = Professor(name="Olfa Other", email="olfa.other@example.com", specialties="AM Java")
db.add_all([program, karim, sonia, other])
db.flush()
karim_class = ClassGroup(name="AM-KARIM", program_id=program.id, professor_id=karim.id, professor_name=karim.name, status=ClassStatus.ONGOING,
                         start_date=datetime.combine(today - timedelta(days=7), dtime(18, 0)), total_weeks=4, start_time=dtime(18, 0),
                         end_time=dtime(20, 0), days_of_week="mon")
other_class = ClassGroup(name="AM-OLFA", program_id=program.id, professor_id=other.id, professor_name=other.name, status=ClassStatus.ONGOING,
                         start_date=datetime.combine(today - timedelta(days=7), dtime(9, 0)), total_weeks=4, start_time=dtime(9, 0),
                         end_time=dtime(11, 0), days_of_week="mon")
db.add_all([karim_class, other_class])
db.flush()
tomorrow, after = today + timedelta(days=1), today + timedelta(days=2)
in_ten = today + timedelta(days=10)
db.add_all([ClassSession(class_group_id=karim_class.id, week_number=2, session_date=day, start_time=dtime(18, 0), end_time=dtime(20, 0),
                         topic="Les boucles")
            for day in (tomorrow, after, in_ten)])
ali = Candidate(full_name="Ali Learner", email="ali.learner@example.com", phone="+216 98 000 111", university="ENIT", city="Tunis",
                admin_notes="Wants to work in data.")
bob = Candidate(full_name="Bob Elsewhere", email="bob.elsewhere@example.com")
db.add_all([ali, bob])
db.flush()
ali_reg = Registration(candidate_id=ali.id, program_id=program.id, program_name=program.name, class_group_id=karim_class.id,
                       status=RegistrationStatus.ASSIGNED, payment_status=PaymentStatus.PAID, total_price=390.0, paid_amount=390.0)
bob_reg = Registration(candidate_id=bob.id, program_id=program.id, program_name=program.name, class_group_id=other_class.id,
                       status=RegistrationStatus.ASSIGNED, payment_status=PaymentStatus.PAID, total_price=390.0, paid_amount=390.0)
db.add_all([ali_reg, bob_reg])
db.flush()
db.add(Quiz(candidate_id=ali.id, registration_id=ali_reg.id, course_name=program.name, kind="level", angle="placement", questions="[]",
            answers="[]", access_token="L" * 24, prepared_at=datetime.utcnow() - timedelta(days=9), sent_at=datetime.utcnow() - timedelta(days=9),
            completed_at=datetime.utcnow() - timedelta(days=8), assessed_level="Intermediate",
            analysis=json.dumps({"level": "intermediate", "said": "basics", "checks": {"asked": 4, "right": 3}})))
db.add(Quiz(candidate_id=ali.id, registration_id=ali_reg.id, class_group_id=karim_class.id, course_name=program.name, kind="weekly",
            week_number=1, questions="[]", answers="[]", access_token="W" * 24, sent_at=datetime.utcnow() - timedelta(days=3),
            completed_at=datetime.utcnow() - timedelta(days=2), score=75.0, improvement_areas="Les boucles for"))
db.commit()
auth.create_user(db, email="karim.absent@example.com", name="Karim Absent", password="karim-prof-1", role=auth.PROFESSOR, professor_id=karim.id)
karim_web = signed_in("karim.absent@example.com", "karim-prof-1")
KEY = f"professor:{karim.id}"
person = team_messages.person(db, KEY)


def absence_rows():
    db.expire_all()
    return db.query(ProfessorAbsence).filter(ProfessorAbsence.professor_id == karim.id).order_by(ProfessorAbsence.created_at).all()


def last_out(channel=None):
    db.expire_all()
    query = db.query(TeamMessage).filter(TeamMessage.person == KEY, TeamMessage.direction == "out")
    if channel:
        query = query.filter(TeamMessage.channel == channel)
    return query.order_by(TeamMessage.created_at.desc()).first()


def clear():
    for absence in absence_rows():
        db.delete(absence)
    db.query(SessionReplacement).delete()
    db.query(TeamMessage).filter(TeamMessage.person == KEY).delete()
    db.query(Notification).delete()
    db.commit()


# ---- A. Reading the words ----
day = date(2026, 11, 24)       # a Tuesday
read = lambda text, **kw: absence_messages.read(text, today=day, next_session=date(2026, 11, 26), **kw)      # noqa: E731
said = read("Bonjour, je serai absent demain car j'ai un rendez-vous chez le médecin.")
check("reader: “je serai absent demain car …”: tomorrow, their reason", said["absence"] == "me" and said["periods"] == [(date(2026, 11, 25), date(2026, 11, 25), None, None)]
      and said["reason"] == "j'ai un rendez-vous chez le médecin", said)
check("reader: a weekday is the next one", read("Je ne pourrai pas venir jeudi")["periods"][0][0] == date(2026, 11, 26))
check("reader: a period with its month", read("Je serai absente du 25 au 28 novembre")["periods"] == [(date(2026, 11, 25), date(2026, 11, 28), None, None)])
check("reader: hours, when both are said", read("je ne pourrai pas assurer la séance de demain de 18h à 20h")["periods"][0][2:] == (dtime(18, 0), dtime(20, 0)))
check("reader: English", read("I won't be able to make it tomorrow, sorry")["absence"] == "me" and read("I'll be away next week")["periods"]
      == [(date(2026, 11, 30), date(2026, 12, 6), None, None)])
check("reader: Tunisian", read("ma najjamch nji ghodwa, 3andi dharf")["absence"] == "me" and read("lethnin el jey manjich")["periods"][0][0] == date(2026, 11, 30))
check("reader: Arabic", read("لن أستطيع الحضور غدا بسبب المرض")["absence"] == "me" and read("سأتغيب يوم الخميس")["periods"][0][0] == date(2026, 11, 26)
      and read("لن أستطيع الحضور غدا")["language"] == "ar")
check("reader: a length", read("je serai absent pendant 3 jours à partir de lundi")["periods"] == [(date(2026, 11, 30), date(2026, 12, 2), None, None)])
check("reader: “la prochaine séance” is their next session", read("Je ne pourrai pas venir la prochaine séance")["periods"][0][0] == date(2026, 11, 26))
check("reader: two days apart, two periods; two days in a row, one", len(read("je serai absent lundi et mercredi")["periods"]) == 2
      and len(read("absent demain et après-demain")["periods"]) == 1)
check("reader: the date written wins over a wrong weekday next to it", read("Je ne pourrai pas être présente samedi 29/11")["periods"]
      == [(date(2026, 11, 29), date(2026, 11, 29), None, None)])
check("reader: “dans 2 jours” is a day, not two", read("je serai absent dans 2 jours")["periods"] == [(date(2026, 11, 26), date(2026, 11, 26), None, None)])
check("reader: “jusqu'au 30” from today", read("Absent jusqu'au 30")["periods"] == [(day, date(2026, 11, 30), None, None)])
check("reader: not an absence (someone else, late, not absent, how to, a greeting)", not any(read(text)["absence"] for text in (
    "Le candidat Sami sera absent demain", "Les candidats absents demain seront prévenus ?", "je serai en retard demain",
    "Je ne serai pas absent demain", "Comment déclarer une absence ?", "Merci, à demain !", "Bonne séance demain à tous", "tu seras absent demain ?")))
check("reader: an absence without a day, and one gone by", read("Je serai absent")["periods"] == [] and read("j'étais absent hier, désolé")["past"])
check("reader: they will come after all", read("Finalement je serai là jeudi")["after_all"] and not read("je ne serai pas là jeudi")["after_all"])

# ---- B. A WhatsApp message: the request waits for the admin, with who could replace them ----
clear()
row = team_messages.receive(db, KEY, "Bonjour, je ne pourrai pas venir demain, je suis malade.", "whatsapp", message_id="wa:1")
rows = absence_rows()
absence = rows[0] if rows else None
check("WhatsApp: a request, waiting for the admin even with someone free (Settings say “nobody”)", len(rows) == 1 and absence.status == "requested"
      and absence.absence_date == tomorrow and absence.came_by == "whatsapp", [(item.status, item.absence_date, item.came_by) for item in rows])
check("WhatsApp: their words and the message are kept with it", absence is not None and "malade" in (absence.words or "")
      and absence.team_message_id == row.id and absence.reason == "malade", absence and (absence.words, absence.reason))
db.refresh(row)
check("WhatsApp: the message knows its absence", row.absence_id == absence.id and row.absence_state == "read" and row.suggestion is None)
notes = db.query(Notification).all()
request_note = next((note for note in notes if note.category == "ABSENCE_REQUEST"), None)
check("WhatsApp: one notification for the admin, the absence's own, with who is free", len(notes) == 1 and request_note is not None
      and "on WhatsApp" in request_note.message and "Sonia Free" in request_note.message and "Check the days" in request_note.message,
      [(note.category, note.title, note.message) for note in notes])
answer = last_out("whatsapp")
check("WhatsApp: they are answered on WhatsApp, in French, with the session", answer is not None and "Bien reçu" in answer.body
      and "AM-KARIM" in answer.body and answer.author == team_messages.ASSISTANT and answer.status == "to_send", answer and answer.body)
shown = dynamic_words.shown(db, request_note.message, "fr", dynamic_words.words_for(db, "fr"))
check("WhatsApp: the admin's notification reads in French, who is free included", "a écrit sur WhatsApp" in shown and "libre" in shown
      and "Sonia Free" in shown, shown)
shown_ar = dynamic_words.shown(db, request_note.message, "ar", dynamic_words.words_for(db, "ar"))
check("WhatsApp: and in Arabic", "واتساب" in shown_ar and "Sonia Free" in shown_ar, shown_ar)

page = admin.get("/inbox/team?person=" + KEY, headers=PAGE).text
check("conversation: the absence read shows under the message, with Accept and Refuse", "An absence read in this message" in page
      and f"/professors/absences/{absence.id}/accept" in page and "Sonia Free" in page and "Correct the days" in page)
page = admin.get("/professors", headers=PAGE).text
check("Professors › Absences: where it was read, their words, and the days to correct", "Read in their WhatsApp message" in page
      and "je suis malade" in page and f"/professors/absences/{absence.id}/period" in page and "Their conversation" in page)
response = admin.post(f"/professors/absences/{absence.id}/period", data={"absence_date": after.isoformat(), "end_date": after.isoformat(),
                                                                         "back": f"/professors?absence={absence.id}#absences"})
db.refresh(absence)
check("correct the days: the request now says the right day, still waiting", response.status_code == 303 and absence.absence_date == after
      and absence.status == "requested" and "The days are corrected" in where(response), where(response))
response = admin.post(f"/professors/absences/{absence.id}/period", data={"absence_date": (today - timedelta(days=1)).isoformat()})
check("correct the days: a day gone by is refused", "error=" in response.headers["location"])
response = admin.post(f"/professors/absences/{absence.id}/accept", data={"back": f"/inbox/team?person={KEY}"})
db.refresh(absence)
asked = db.query(SessionReplacement).filter(SessionReplacement.absent_professor_id == karim.id).all()
check("accepted from the conversation: back to it, and the colleague is asked to replace them", response.status_code == 303
      and where(response).startswith(f"/inbox/team?person={KEY}") and absence.status == "accepted"
      and any(item.asked_professor_id == sonia.id for item in asked), (where(response), absence.status, [(item.status, item.asked_professor_id) for item in asked]))
page = admin.get("/inbox/team?person=" + KEY, headers=PAGE).text
check("conversation: once decided, it says so", "An absence read in this message" in page and "Accepted" in page
      and f"/professors/absences/{absence.id}/accept" not in page)
check("a back address elsewhere is not followed", absences is not None and __import__("app.api.professors", fromlist=["_safe"])._safe("https://evil.example")
      == "/professors#absences")

# ---- C. Email: their own words only, the subject of ours and the quote are not read ----
clear()
mails.clear()
team_messages.from_email(db, sender="karim.absent@example.com", subject="Re: Votre absence est acceptée",
                         body="Merci beaucoup !\n\nLe lun. 23 nov. 2026, 9antra a écrit :\n> Votre absence du 25/11 est acceptée.\n> Bon courage !")
check("email: a thank-you answering our email is not an absence (quote and subject left out)", absence_rows() == [])
team_messages.from_email(db, sender="karim.absent@example.com", subject="Absence",
                         body="Bonjour,\nJe ne pourrai pas assurer la séance de demain de 18h à 20h.\nKarim")
rows = absence_rows()
check("email: their own email: a request for those hours", len(rows) == 1 and rows[0].came_by == "email" and rows[0].absence_date == tomorrow
      and rows[0].start_time == dtime(18, 0) and rows[0].end_time == dtime(20, 0), [(item.came_by, item.absence_date, item.start_time) for item in rows])
check("email: they are answered by email", any(mail["to"] == "karim.absent@example.com" and "bien reçue" in mail["subject"].lower()
                                              and "Bien reçu" in mail["text"] for mail in mails), [(mail["to"], mail["subject"]) for mail in mails])

# ---- D. No day said: they are asked which one, and their answer gives it ----
clear()
first = team_messages.receive(db, KEY, "Je serai absent, désolé.", "app")
db.refresh(first)
answer = last_out("app")
check("no day: nothing noted yet, they are asked which day", absence_rows() == [] and first.absence_state == "asked_when"
      and answer is not None and "Quel jour" in answer.body, answer and answer.body)
note = db.query(Notification).filter(Notification.category == "TEAM_MESSAGE").first()
check("no day: the admin is told they were asked", note is not None and "did not say when" in note.title, note and note.title)
team_messages.receive(db, KEY, "jeudi" if (3 - today.weekday()) % 7 > 0 else "demain", "app")
rows = absence_rows()
check("their answer gives the day: the request, with both messages", len(rows) == 1 and rows[0].came_by == "app" and "absent" in rows[0].words
      and rows[0].status == "requested", [(item.absence_date, item.words) for item in rows])
db.refresh(first)
check("the first message now knows its absence", first.absence_id == rows[0].id and first.absence_state == "read")

# ---- E. "Finalement je serai là": taken back ----
waiting = rows[0]
team_messages.receive(db, KEY, "Finalement je serai là, oubliez ma demande.", "app")
db.refresh(waiting)
check("after all: their request that waited is taken back", waiting.status == "cancelled", waiting.status)
answer = last_out("app")
check("after all: they are told, and so is the admin", answer is not None and "retirée" in answer.body and db.query(Notification).filter(
    Notification.title.like("%will come after all%")).count() == 1)

# ---- F. A refusal answered by message ----
clear()
team_messages.receive(db, KEY, "je serai absent demain", "app")
absence = absence_rows()[0]
admin.post(f"/professors/absences/{absence.id}/refuse", data={"note": "Personne ne peut vous remplacer.", "back": "/professors#absences"})
db.refresh(absence)
check("refused: they can answer", absence.status == "refused" and absence.token)
team_messages.receive(db, KEY, "Je ne peux toujours pas venir, c'est une urgence familiale.", "app")
db.refresh(absence)
check("refused, “je ne peux toujours pas venir”: back before the admin (insists), with their words", absence.status == "insists"
      and "urgence familiale" in (absence.response or ""), (absence.status, absence.response))
admin.post(f"/professors/absences/{absence.id}/refuse", data={"note": "Vraiment désolé.", "back": "/professors#absences"})
team_messages.receive(db, KEY, "D'accord, je serai là.", "app")
db.refresh(absence)
check("refused, “je serai là”: closed, they come", absence.status == "refused" and absence.response == "Je serai là." and absence.token is None,
      (absence.status, absence.response))
check("a refusal answered: no second request was made", len(absence_rows()) == 1)

# ---- G. Not an absence, not a professor, other languages ----
clear()
before = len(absence_rows())
for text in ("Le candidat Sami sera absent demain", "je serai en retard demain", "j'étais absent hier, désolé", "Où est la salle 3 ?"):
    team_messages.receive(db, KEY, text, "app")
check("not an absence: nothing noted, the admin gets the plain message", len(absence_rows()) == before
      and db.query(Notification).filter(Notification.category == "TEAM_MESSAGE").count() == 4
      and db.query(Notification).filter(Notification.category == "ABSENCE_REQUEST").count() == 0)
member = auth.create_user(db, email="team.member@example.com", name="Tara Team", password="tara-team-12", role=auth.STAFF)
team_messages.receive(db, f"user:{member.id}", "je serai absent demain", "app")
check("a team member's absence words are not read as a professor's", db.query(ProfessorAbsence).count() == len(absence_rows()))
clear()
team_messages.receive(db, KEY, "لن أستطيع الحضور غدا", "whatsapp", message_id="wa:ar")
answer = last_out("whatsapp")
check("Arabic: noted, and answered in Arabic", len(absence_rows()) == 1 and answer is not None and "وصلتنا رسالتك" in answer.body)
clear()
team_messages.receive(db, KEY, "Sorry, I can't teach tomorrow.", "sms", message_id="sms:en")
answer = last_out("sms")
check("English by SMS: noted, answered in English by SMS", len(absence_rows()) == 1 and absence_rows()[0].came_by == "sms"
      and answer is not None and answer.body.startswith("Hello"))
team_messages.receive(db, KEY, "Sorry, I can't teach tomorrow.", "app")
check("the same absence again: not noted twice, they are told it is there", len(absence_rows()) == 1 and "already noted" in last_out("app").body)
clear()
team_messages.receive(db, KEY, "je serai absent du 1/1 au 30/6", "app")
check("longer than three months: the admin is told, no request", absence_rows() == [] and db.query(Notification).filter(
    Notification.title.like("%more than three months%")).count() == 1)

# ---- H. The professor's space says it ----
clear()
team_messages.receive(db, KEY, "je serai absent demain", "app")
page = karim_web.get("/teacher/space", headers=PAGE).text
check("their space: the request, marked as read in their message, and how to simply write it", "Read in your message" in page
      and "simply write it to the centre" in page)

# ---- I. What professors see about their candidates ----
check("by default every professor sees the learning and the profile, not the contact, payments or notes",
      professor_sees.for_everyone(db) == professor_sees.DEFAULT and "contact" not in professor_sees.DEFAULT)
page = karim_web.get("/teacher/candidates", headers=PAGE)
check("My candidates: their class's candidates, with the level and the weekly results", page.status_code == 200 and "Ali Learner" in page.text
      and "Intermediate" in page.text and "75%" in page.text and "Bob Elsewhere" not in page.text, page.status_code)
page = karim_web.get(f"/teacher/candidates/{ali.id}", headers=PAGE)
check("a candidate's file: level check, weekly questions, presence; their email kept by the admin", page.status_code == 200
      and "Level check" in page.text and "Weekly questions" in page.text and "Les boucles for" in page.text
      and "ali.learner@example.com" not in page.text and "Kept by the admin" in page.text and "Email and phone" in page.text)
check("another class's candidate: not found", karim_web.get(f"/teacher/candidates/{bob.id}", headers=PAGE).status_code == 404)
check("the menu has My candidates", 'href="/teacher/candidates"' in karim_web.get("/teacher", headers=PAGE).text)
response = admin.post("/professors/sees", data={"preset": "names"})
db.expire_all()
check("the admin: every professor sees their names only", response.status_code == 303 and professor_sees.for_everyone(db) == ())
page = karim_web.get(f"/teacher/candidates/{ali.id}", headers=PAGE).text
check("names only: the file keeps everything back", "Level check" not in page.split("Kept by the admin")[0] and "Les boucles for" not in page)
page = karim_web.get(f"/classes/{karim_class.id}/course?week=1", headers=PAGE).text
check("names only: the course page shows no one's result", "Each candidate's result stays with the admin" in page)
response = admin.post(f"/professors/{karim.id}/sees", data={"mode": "own", "parts": ["level", "contact", "weekly", "engagement"]})
db.expire_all()
check("one professor's own choice", response.status_code == 303 and professor_sees.of(db, karim) == ("level", "weekly", "engagement", "contact"))
page = karim_web.get(f"/teacher/candidates/{ali.id}", headers=PAGE).text
check("their own choice: the email shows, the presence does not", "ali.learner@example.com" in page and "Sessions marked" not in page
      and "Presence" in page.split("Kept by the admin")[1])
page = karim_web.get(f"/classes/{karim_class.id}/course?week=1", headers=PAGE).text
check("the course page: each one's result, the name leading to their file", "Each candidate's result stays with the admin" not in page
      and f"/teacher/candidates/{ali.id}" in page)
page = karim_web.get(f"/classes/{karim_class.id}/attendance", headers=PAGE).text
check("the presence sheet: the name leads to their file in the professor's space", f"/teacher/candidates/{ali.id}" in page
      and f'href="/candidate/{ali.id}' not in page)
reply = professor_assistant.answer(db, "quel est le niveau de mes candidats ?", user=auth.CurrentUser(
    id="x", name="Karim", email="karim.absent@example.com", role=auth.PROFESSOR, professor_id=karim.id, permissions=None), lang="fr")
check("Yasmine: the levels, when they may see them", "Ali Learner" in reply["reply"], reply["reply"][:200])
named = professor_assistant.answer(db, "Ali Learner", user=auth.CurrentUser(id="x", name="Karim", email="karim.absent@example.com",
                                                                           role=auth.PROFESSOR, professor_id=karim.id, permissions=None), lang="en")
check("Yasmine: a candidate by name, with their email when it is opened, and a link to their file", "ali.learner@example.com" in named["reply"]
      and any(link.get("url") == f"/teacher/candidates/{ali.id}" for link in named.get("links", [])), named)
admin.post(f"/professors/{karim.id}/sees", data={"mode": "everyone"})
db.expire_all()
check("back to what every professor sees", professor_sees.own_of(karim) is None and professor_sees.of(db, karim) == ())
reply = professor_assistant.answer(db, "quel est le niveau de mes candidats ?", user=auth.CurrentUser(
    id="x", name="Karim", email="karim.absent@example.com", role=auth.PROFESSOR, professor_id=karim.id, permissions=None), lang="en")
check("Yasmine: the levels stay with the admin when not opened", "stay with the admin" in reply["reply"] and "Ali Learner" not in reply["reply"],
      reply["reply"][:200])
page = admin.get("/professors", headers=PAGE).text
check("Professors page: the tab, the parts for everyone, each professor's line", "What they see" in page and 'action="/professors/sees"' in page
      and f'id="sees-{karim.id}"' in page and "Sees about their candidates" in page)
check("the admin without classes: My candidates leads to the choice", admin.get("/teacher/candidates", headers=PAGE).headers.get("location") == "/professors#sees")
admin.post("/professors/sees", data={"parts": list(professor_sees.DEFAULT)})

# ---- J. Translations ----
from app.services.translation_seed import MORE  # noqa: E402

check("French and Arabic for the new pages", all(text in MORE for text in (
    "What they see", "My candidates", "Every professor sees", "Like every professor", "Their own choice", "Level check results",
    "Weekly questions results", "Kept by the admin", "An absence read in this message", "Read in their WhatsApp message",
    "Not these days? Correct them", "Correct the days")), [text for text in ("What they see", "My candidates", "Every professor sees",
                                                                              "Like every professor", "Their own choice", "Kept by the admin",
                                                                              "An absence read in this message") if text not in MORE])

db.close()
check.done()
