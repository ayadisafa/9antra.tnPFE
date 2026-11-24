"""Registrations by email, how things work, course questions only from a class in progress, files only when the admin
allows them, and the second program: a candidate who asks how registering, paying, the placement or the course work is
answered from the rules (French, English, Tunisian, Arabic; a stranger too), only when they ask; a candidate who asks to
register in another program becomes the admin's request (one tap), or is told they already are; a course question from
a candidate whose class has not started, has ended, or who has no class is told why and goes nowhere, while one from a
running class goes to the professor with the passage of their own course; the course files wait until the admin allows
them at the top of the course page (one button in the bell), then go, and the professor may attach a file to an answer
only then; a paid registration held while the candidate's other class runs gets a class added when that class ends;
and in the first month of the program they follow, a calendar lets them choose the month the new one starts.
Runs on a COPY; email and WhatsApp are fakes, nothing leaves this machine."""
import os
from datetime import datetime, time as dtime, timedelta
from urllib.parse import unquote_plus

import testenv

testenv.prepare("registration_course_rules")
check = testenv.Checks()

import app.main as main

main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import Candidate, ClassGroup, ClassStatus, Professor, Program, Registration, User, UserSession
from app.models.candidate_email import CandidateEmail
from app.models.course_material import ClassMaterial, ClassWeek
from app.models.notification import Notification
from app.models.registration import PaymentStatus, RegistrationStatus
from app.models.team_message import TeamMessage
from app.services import (auth, course_questions, course_requests, email_assistant as ea, email_threads as et, enrollment_service,
                          how_it_works, lookups, monthly, next_start, notification_fixes, registration_requests, reply_writer)
from app.services.schedule_utils import class_start_dt, local_now
from app.services.settings_service import get_settings

mails = []


def fake_attempt(recipient, subject, text, html, message_id, in_reply_to, references, files=None, inline=None):
    mails.append({"to": recipient, "subject": subject, "text": text, "files": [item.filename for item in (files or [])]})
    return None, False


et._attempt = fake_attempt
et.smtp_configured = lambda: True
ea.model_available = lambda: False
reply_writer.reformulate = lambda *args, **kwargs: None


def to(address):
    return [mail for mail in mails if mail["to"] == address]


def last_text(address):
    found = to(address)
    return found[-1]["text"] if found else ""


def where(response):
    return unquote_plus(response.headers.get("location", ""))


db = SessionLocal()
db.query(UserSession).delete()
db.query(User).delete()
db.commit()
auth._admin_exists = False
auth.create_user(db, email="admin@test.local", name="Safa Admin", password="reg-course-1", role=auth.ADMIN)
admin = TestClient(main.app, follow_redirects=False)
admin.post("/login", data={"email": "admin@test.local", "password": "reg-course-1"})
settings = get_settings(db)
settings.email_auto_reply_mode = "auto"
settings.centre_ribs = "RIB 08 006 0123456789 12"
settings.auto_create_class_on_payment = True
settings.next_class_gap_days = 10
db.commit()

# ---- A. What a message asks of how things work ----
for text, expected in [("Comment se passe l'inscription ?", ["registration"]), ("How does registration work?", ["registration"]),
                       ("Quels sont les moyens de paiement ?", ["payment"]), ("On paie par mois ?", ["payment"]), ("kifech nkhallas ?", ["payment"]),
                       ("كيف ندفع؟", ["payment"]), ("Comment se déroulent les cours ?", ["course"]), ("kifech tetsar el 9raya ?", ["course"]),
                       ("Comment se fait l'affectation aux classes ?", ["placement"]), ("How are the groups formed?", ["placement"]),
                       ("كيف يتم توزيع المجموعات؟", ["placement"]), ("Bonjour, comment ça marche ?", list(how_it_works.TOPICS))]:
    check(f"how things work is read: {text}", how_it_works.topics(text) == expected, how_it_works.topics(text))
for text in ("Combien coûte la formation ?", "Comment s'inscrire ?", "Je veux annuler mon inscription, comment faire ?",
             "comment ça marche le lien zoom de la séance de demain", "Quelle est la différence entre une liste et un tuple ?"):
    check(f"…and not read where it is not asked: {text}", how_it_works.topics(text) == [], how_it_works.topics(text))
check("a wish to register in a program is read (French, English, Tunisian)", all(registration_requests.asks_for_a_place("", text) for text in (
    "je veux m'inscrire aussi à la formation Python", "I would like to register for Python", "n7eb nsajel fi python")))
check("…not a thank you, a payment, or leaving", not any(registration_requests.asks_for_a_place("", text) for text in (
    "Merci pour l'inscription", "je veux faire le paiement de Python", "Je veux annuler mon inscription à Python")))

# ---- B. Programs, a professor, classes in every state, candidates ----
alpha = Program(name="RC Alpha Data", total_duration_days=90, price_online=300.0, price_onsite=400.0, is_approved=True)
beta = Program(name="RC Beta Web", total_duration_days=60, price_online=250.0, price_onsite=350.0, is_approved=True)
gamma = Program(name="RC Gamma Cloud", total_duration_days=60, price_online=200.0, price_onsite=200.0, is_approved=True)
delta = Program(name="RC Delta Secure", total_duration_days=60, price_online=220.0, price_onsite=220.0, is_approved=True)
eps = Program(name="RC Epsilon Design", total_duration_days=60, price_online=210.0, price_onsite=210.0, is_approved=True)
db.add_all([alpha, beta, gamma, delta, eps])
db.flush()
nour = Professor(name="RC Nour", specialties="RC Alpha Data", email="rc.nour@example.com", phone="22 444 666")
db.add(nour)
db.flush()
auth.create_user(db, email="rc.nour.login@example.com", name="RC Nour", password="rc-nour-pass-1", role=auth.PROFESSOR, professor_id=nour.id)
prof = TestClient(main.app, follow_redirects=False)
prof.post("/login", data={"email": "rc.nour.login@example.com", "password": "rc-nour-pass-1"})
now = local_now()


def group(name, program, status, start, weeks=12, professor=None):
    one = ClassGroup(name=name, program_id=program.id, professor_id=professor.id if professor else None, professor_name=professor.name if professor else None,
                     status=status, start_date=start, total_weeks=weeks, start_time=dtime(9, 0), end_time=dtime(13, 0), days_of_week="sat",
                     current_week=1 if status == ClassStatus.ONGOING else 0)
    db.add(one)
    db.flush()
    return one


running = group("RC-RUN", alpha, ClassStatus.ONGOING, now - timedelta(days=5), professor=nour)
running_two = group("RC-RUN2", alpha, ClassStatus.ONGOING, now - timedelta(days=5), professor=nour)
soon = group("RC-SOON", beta, ClassStatus.NOT_STARTED, now + timedelta(days=20))
done = group("RC-DONE", gamma, ClassStatus.COMPLETED, now - timedelta(days=100), weeks=8)


def person(name, email, program, klass=None, paid=True, status=None, phone=None):
    one = Candidate(full_name=name, email=email, phone=phone)
    db.add(one)
    db.flush()
    price = program.price_online
    row = Registration(candidate_id=one.id, program_id=program.id, program_name=program.name, total_amount=price, total_price=price,
                       paid_amount=price if paid else 0, payment_status=PaymentStatus.PAID if paid else PaymentStatus.UNPAID, months_counted=1,
                       status=status or (RegistrationStatus.ASSIGNED if klass is not None else RegistrationStatus.PENDING),
                       class_group_id=klass.id if klass is not None else None, delivery_mode="online")
    db.add(row)
    db.commit()
    return one, row


lina, lina_alpha = person("Lina Running", "rc.lina@example.com", alpha, running)
omar, _ = person("Omar Soon", "rc.omar@example.com", beta, soon)
sara, _ = person("Sara Done", "rc.sara@example.com", gamma, done, status=RegistrationStatus.COMPLETED)
hedi, _ = person("Hedi Waiting", "rc.hedi@example.com", alpha)
rim, _ = person("Rim Unpaid", "rc.rim@example.com", alpha, paid=False)
counter = iter(range(1, 999))


def ask(candidate, body, subject="Question"):
    key = f"<rc-{next(counter)}@example.com>"
    ea.ingest_inbound(db, sender=candidate.email if hasattr(candidate, "email") else candidate, subject=subject, body=body, message_id=key)
    db.expire_all()
    return db.query(CandidateEmail).filter(CandidateEmail.message_id == key).first()


# ---- C. How things work, answered only when asked ----
mails.clear()
asked = ask(lina, "Bonjour, comment se fait le paiement ?")
text = last_text(lina.email)
check("a candidate asking how paying works is answered alone", asked.status == "replied" and "prix par mois" in text, (asked.status, asked.analysis))
check("…with the centre's own bank details and the receipt to send", "RIB 08 006 0123456789 12" in text and "photo ou le PDF du reçu" in text)
check("…the reminder and the pause days from the settings", "jours avant chaque nouveau mois" in text and "met votre accès en pause" in text)
check("…and where they are: up to date", "Pour vous :" in text and "« RC Alpha Data » : vous êtes à jour" in text, text[-300:])
check("…marked as an answer from how things work", '"method": "how"' in (asked.sources or ""))
mails.clear()
ask(rim, "Comment se passe l'affectation dans les classes ?")
text = last_text(rim.email)
check("the placement, said with their own state (placed once the first month is paid)", "Dès que le premier mois est réglé" in text
      and "vous serez placé(e) dans une classe dès le paiement du premier mois" in text and "Une formation à la fois" in text, text[-400:])
mails.clear()
ask(omar, "Comment se déroulent les séances ?")
text = last_text(omar.email)
check("how the course runs, with their class's days and hours", "Les séances ont lieu chaque semaine" in text and "Votre classe RC-SOON" in text
      and "09:00" in text and "vos questions sur le cours vont à votre formateur" in text, text[-400:])
mails.clear()
ask(hedi, "How does registration work?")
text = last_text(hedi.email)
check("in English", "Registering takes three steps" in text and "registration form" in text, text[:300])
mails.clear()
ask(lina, "kifech nkhallas ?")
check("in Tunisian", "Soum el formation soum chhar" in last_text(lina.email), last_text(lina.email)[:300])
mails.clear()
partly = ask(lina, "Comment payer ? Et est-ce qu'il y a un certificat à la fin ?")
check("asked with something it does not answer (a certificate): it waits for the admin with the draft", partly.requires_admin
      and not to(lina.email) and '"method": "how"' in (partly.sources or ""), (partly.status, partly.analysis))
mails.clear()
ask("rc.stranger@example.com", "Bonjour, comment se passe l'inscription ?")
text = last_text("rc.stranger@example.com")
check("somebody not registered yet gets the steps too, with the form's link", "trois étapes" in text and "formulaire d'inscription" in text, text[:300])
check("…and only once (the form's link is not said twice)", text.count("formulaire d'inscription") == 1, text)

# ---- D. A candidate asks to register in another program ----
mails.clear()
before = db.query(Notification).filter(Notification.category == "REGISTRATION_REQUEST").count()
asked = ask(lina, "Bonjour, je voudrais m'inscrire aussi à la formation RC Beta Web.")
request = (db.query(Notification).filter(Notification.category == "REGISTRATION_REQUEST", Notification.candidate_id == lina.id)
           .order_by(Notification.created_at.desc()).first())
text = last_text(lina.email)
check("a candidate's wish to register in another program becomes the admin's request", request is not None and "RC Beta Web" in request.title, asked.analysis)
check("…they are told it is passed on, with its price and when it can start", "transmise à l'équipe" in text and "250 DT par mois en ligne" in text
      and "Comme vous suivez déjà « RC Alpha Data »" in text, text)
fix = notification_fixes.fix_for(db, request)
check("…the bell offers one button that registers them", fix is not None and fix["label"] == "Register them in RC Beta Web", fix)
response = admin.post(f"/candidate/requests/{request.id}/accept")
db.expire_all()
check("…which registers them in it", response.status_code == 303 and any(item.program_id == beta.id for item in db.get(Candidate, lina.id).registrations))
mails.clear()
ask(omar, "Je veux m'inscrire à RC Beta Web")
check("already registered in it: told so, and where they are", "Vous êtes déjà inscrit(e) à « RC Beta Web »" in last_text(omar.email)
      and "classe RC-SOON, qui commence le" in last_text(omar.email), last_text(omar.email))
ask(lina, "Merci pour l'inscription à RC Alpha Data, tout est clair.")
check("a thank-you for the registration is not a request", db.query(Notification).filter(Notification.category == "REGISTRATION_REQUEST").count() == before + 1)

# ---- E. Course questions only from a class in progress ----
db.add(ClassWeek(class_group_id=running.id, week_number=1,
                 notes="Une liste se modifie : on peut ajouter ou retirer des éléments. Un tuple ne change plus une fois créé, il est plus rapide."))
db.commit()
QUESTION = "Quelle est la différence entre une liste et un tuple ?"
mails.clear()
asked = ask(lina, QUESTION)
rows = db.query(TeamMessage).filter(TeamMessage.question_candidate_id == lina.id, TeamMessage.answered_at.is_(None)).all()
text = last_text(lina.email)
check("a course question from a running class goes to its professor", len(rows) == 1 and rows[0].person == f"professor:{nour.id}", asked.analysis)
check("…and the system answers too: the passage of their own course", "voici ce que votre cours en dit (semaine 1, les notes de votre formateur)" in text
      and "Un tuple ne change plus" in text, text)
check("…the professor sees that passage with the question", "Ce que votre cours en dit" in (rows[0].body or "") if rows else False)
for who, said in ((omar, "commence le"), (sara, "est terminée"), (hedi, "pas encore dans une classe")):
    mails.clear()
    asked = ask(who, QUESTION)
    waiting = db.query(TeamMessage).filter(TeamMessage.question_candidate_id == who.id).count()
    check(f"a course question outside a running class is told why ({said}) and goes to no professor", said in last_text(who.email) and not waiting
          and asked.status == "replied", (last_text(who.email), asked.analysis))
check("…the cloud reader is told so too", any("only while the class is running" in line for line in lookups._rules(db)["rules"]))
check("only a candidate of a running class is told to ask their professor", course_questions.professor_line(db, lina) and not course_questions.professor_line(db, omar))

# ---- F. The course files wait until the admin allows them ----
folder = os.environ["CLASS_FILES_DIR"]
os.makedirs(folder, exist_ok=True)
with open(os.path.join(folder, "rc-week1.pdf"), "wb") as handle:
    handle.write(b"%PDF-1.4 week one")
db.add(ClassMaterial(class_group_id=running.id, week_number=1, filename="semaine1.pdf", stored_name="rc-week1.pdf", content_type="application/pdf",
                     size=17, kind="document"))
db.commit()
page = prof.get("/account/messages").text
check("the professor's answer box says files are not allowed yet", "Files to this class's candidates: not allowed by the admin yet." in page
      and 'name="files"' not in page)
response = prof.post(f"/account/messages/question/{rows[0].id}/answer", data={"body": "Voir le fichier.", "keep_shown": "1"},
                     files={"files": ("aide.pdf", b"%PDF-1.4 aide", "application/pdf")})
db.expire_all()
check("…and a file sent anyway is refused, nothing goes", "not allowed files" in where(response) and db.get(TeamMessage, rows[0].id).answered_at is None, where(response))
mails.clear()
asked = ask(lina, "Bonjour, pouvez-vous m'envoyer le support de la semaine 1 ?")
held = db.query(course_requests.CourseRequest).filter(course_requests.CourseRequest.candidate_id == lina.id).all()
note = db.query(Notification).filter(Notification.category == "COURSE_FILES_HELD").first()
check("a request for files not allowed waits, the candidate is told so", len(held) == 1 and held[0].status == "waiting"
      and "partagés quand l'équipe les ouvre" in last_text(lina.email) and not to(lina.email)[-1]["files"], asked.analysis)
check("…the admin is asked with one button that allows them", note is not None and notification_fixes.fix_for(db, note)["label"] == "Allow the files for RC-RUN")
page = admin.get(f"/classes/{running.id}/course").text
check("the switch sits at the top of the course page, with the request waiting", page.index('id="files-switch"') < page.index('class="ui-head"')
      and "The course files stay here" in page and "Allow candidates to receive them" in page and '<span class="cf-count">1</span>' in page)
page = prof.get(f"/classes/{running.id}/course").text
check("…the professor sees it, without the button", "The course files stay here" in page and "Allow candidates to receive them" not in page)
response = prof.post(f"/classes/{running.id}/course/files-allowed", data={"on": "1"})
db.expire_all()
check("…only the admin can allow them", not db.get(ClassGroup, running.id).files_to_candidates and "Only the admin" in where(response))
mails.clear()
response = admin.post(f"/classes/{running.id}/course/files-allowed", data={"on": "1"})
db.expire_all()
check("allowed: the request waiting goes at once, with the file", db.get(ClassGroup, running.id).files_to_candidates
      and any("semaine1.pdf" in mail["files"] for mail in to(lina.email)) and db.get(course_requests.CourseRequest, held[0].id).status == "sent", where(response))
check("…and the bell's question is settled", db.get(Notification, note.id).status == "settled")
mails.clear()
nada, _ = person("Nada Running", "rc.nada@example.com", alpha, running)      # a candidate with few answers today (at most 6 a day go alone)
asked = ask(nada, "Envoyez-moi le support de la semaine 1 svp")
check("from now on the files go when asked", any("semaine1.pdf" in mail["files"] for mail in to(nada.email)), (asked.status, asked.analysis))
page = prof.get("/account/messages").text
check("the professor can now attach a file to an answer", 'name="files"' in page and 'enctype="multipart/form-data"' in page)
mails.clear()
response = prof.post(f"/account/messages/question/{rows[0].id}/answer", data={"body": "Voici une fiche qui résume la différence.", "keep_shown": "1"},
                     files={"files": ("liste-tuple.pdf", b"%PDF-1.4 fiche", "application/pdf")})
check("…and it reaches the candidate with the answer", response.status_code == 303 and any("liste-tuple.pdf" in mail["files"] for mail in to(lina.email)), where(response))

# ---- G. Held while their other class runs: a class added when it ends ----
settings.auto_create_class_on_payment = False
db.commit()
karim, _ = person("Karim Two", "rc.karim@example.com", alpha, running_two)
karim_delta = Registration(candidate_id=karim.id, program_id=delta.id, program_name=delta.name, total_amount=220, total_price=220, paid_amount=220,
                           payment_status=PaymentStatus.PAID, status=RegistrationStatus.PENDING, months_counted=1, delivery_mode="online")
db.add(karim_delta)
db.commit()
first = enrollment_service.enroll_paid_registration(db, karim_delta)
held_note = enrollment_service.held_for_class_end(db, karim_delta)
check("a paid registration whose candidate follows another class waits (automatic classes off)", first.reason == "busy" and held_note is not None)
check("…and the admin is told a class is added when its sessions are over", "a class is added for them if none is open" in held_note.message)
enrollment_service.complete_class(db, db.get(ClassGroup, running_two.id))
enrollment_service.assign_pending_paid_registrations(db)
db.expire_all()
placed = db.get(Registration, karim_delta.id)
told = (db.query(Notification).filter(Notification.registration_id == karim_delta.id, Notification.category == "ASSIGNMENT")
        .order_by(Notification.created_at.desc()).first())
start = class_start_dt(placed.class_group) if placed.class_group else None
check("when their class ends, a class is added for them and they are placed in it", placed.class_group is not None and placed.class_group.program_id == delta.id
      and start is not None and start.date() >= now.date() + timedelta(days=10), (placed.class_group_id, start))
check("…the admin is told, and the waiting notice is settled", told is not None and told.title == "Their first class ended · placed in a class"
      and db.get(Notification, held_note.id).status == "settled", told.title if told else None)
settings = get_settings(db)
settings.auto_create_class_on_payment = True
db.commit()

# ---- H. In the first month of the program they follow: the calendar ----
yara, yara_alpha = person("Yara Calendar", "rc.yara@example.com", alpha, running)
yara_eps = Registration(candidate_id=yara.id, program_id=eps.id, program_name=eps.name, total_amount=210, total_price=210, paid_amount=210,
                        payment_status=PaymentStatus.PAID, status=RegistrationStatus.PENDING, months_counted=1, delivery_mode="online")
db.add(yara_eps)
db.commit()
mails.clear()
result = enrollment_service.enroll_paid_registration(db, yara_eps)
db.expire_all()
yara_eps = db.get(Registration, yara_eps.id)
wait_mail = next((mail for mail in to(yara.email) if "/start/" in mail["text"]), None)
check("paid while in the first month of another program: placed after it, and emailed a calendar", result.class_group is not None and wait_mail is not None
      and "premier mois de « RC Alpha Data »" in wait_mail["text"], [mail["subject"] for mail in to(yara.email)])
rows_ = next_start.options(db, yara_eps)
check("…the calendar offers each month of the program they follow (stop after month 1, 2, or keep it whole)", [row["after"] for row in rows_] == [1, 2, 3]
      and rows_[-1]["whole"] and rows_[-1]["chosen"], [(row["after"], row["chosen"]) for row in rows_])
visitor = TestClient(main.app, follow_redirects=False)
token = yara_eps.start_token
page = visitor.get(f"/start/{token}")
check("the calendar opens without signing in", page.status_code == 200 and "Je m'arrête après le mois 1" in page.text
      and "Je continue « RC Alpha Data » jusqu'au bout" in page.text and "Votre place est gardée ici" in page.text, page.status_code)
check("…a wrong link opens nothing", visitor.get("/start/not-a-real-token-123456").status_code == 404)
earliest = rows_[0]["from"]
page = visitor.post(f"/start/{token}", data={"after": "1"})
db.expire_all()
yara_alpha, yara_eps = db.get(Registration, yara_alpha.id), db.get(Registration, yara_eps.id)
chosen_start = class_start_dt(yara_eps.class_group).date() if yara_eps.class_group else None
check("choosing to stop after month 1: nothing more is owed after it", yara_alpha.months == 1 and monthly.answer_for(yara_alpha, 2) == "no")
check("…the new program starts the month chosen, in a class of it", chosen_start is not None and earliest <= chosen_start <= earliest + timedelta(days=21)
      and yara_eps.start_choice == "after:1", (chosen_start, earliest))
check("…they see it is noted, and the admin is told", "C'est noté" in page.text and db.query(Notification).filter(
    Notification.category == "NEXT_START_CHOICE", Notification.registration_id == yara_eps.id).count() == 1)
page = visitor.post(f"/start/{token}", data={"after": "3"})
db.expire_all()
check("…and they can change their mind: the whole program again", db.get(Registration, yara_alpha.id).months is None
      and db.get(Registration, yara_eps.id).start_choice == "after:3")

db.close()
check.done()
