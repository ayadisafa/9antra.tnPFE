"""After the sessions: the three QR codes the admin chooses (a rating after each session, the review QR after the last
one, the certificate with a QR code anyone can check), "your sessions are done: complete the payment and keep going"
after the last paid session, their timers and their suggestions on the Reminders page, and a reset on every reminder
(and one for all). Runs on a COPY; email is a fake, nothing leaves this machine."""
from datetime import date, datetime, time as dtime, timedelta
from urllib.parse import unquote_plus

import testenv

testenv.prepare("after_sessions")
check = testenv.Checks()

import app.main as main

main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import Candidate, ClassGroup, ClassStatus, Professor, Program, Registration, User, UserSession
from app.models.after_session import Certificate, FollowupSend, SessionRating
from app.models.classsession import ClassSession
from app.models.feedback import CandidateFeedback
from app.models.registration import PaymentStatus, RegistrationStatus
from app.models.team_message import TeamMessage
from app.models.user import Attendance
from app.services import (after_sessions, auth, certificates, email_files, email_templates, email_threads as et, monthly, qr_codes,
                          reminder_board, reminder_kinds, timings)

mails = []


def fake_attempt(recipient, subject, text, html, message_id, in_reply_to, references, files=None, inline=None):
    mails.append({"to": recipient, "subject": subject, "text": text, "html": html, "files": list(files or []), "inline": list(inline or [])})
    return None, False


et._attempt = fake_attempt
et.smtp_configured = lambda: True


def where(response):
    return unquote_plus(response.headers.get("location", ""))


def to(address):
    return [mail for mail in mails if mail["to"] == address]


db = SessionLocal()
db.query(UserSession).delete()
db.query(User).delete()
db.query(FollowupSend).delete()
db.commit()
auth._admin_exists = False
auth.create_user(db, email="admin@test.local", name="Safa Admin", password="after-sessions-1", role=auth.ADMIN)
admin = TestClient(main.app, follow_redirects=False)
admin.post("/login", data={"email": "admin@test.local", "password": "after-sessions-1"})
visitor = TestClient(main.app, follow_redirects=False)

# ---- A. Off until the admin chooses; the payment one on ----
check("the three QR codes start off: the admin chooses which ones go", not any(email_templates.is_on(db, key) for key in after_sessions.QR_KINDS))
check("“sessions done: complete the payment” is on", email_templates.is_on(db, "sessions_done"))
page = admin.get("/reminders").text
check("the Reminders board has a card for each, with its timer", all(f'id="auto-{key}"' in page for key in after_sessions.KINDS)
      and 'action="/reminders/auto/session_qr/timing"' in page)
check("they are suggested while off, switched on in one click", 'action="/reminders/auto/session_qr/switch"' in page and "Turn it on" in page
      and {item["kind"]["key"] for item in reminder_kinds.built_in(db)} >= set(after_sessions.QR_KINDS))

# ---- B. A two-month program in its first month, a one-month program finished today ----
today = date.today()
now = datetime.combine(today, dtime(12, 0))
long_program = Program(name="AS Two Months", total_duration_days=60, price_online=390.0, price_onsite=390.0, is_approved=True)
short_program = Program(name="AS One Month", total_duration_days=30, price_online=390.0, price_onsite=390.0, is_approved=True)
nour = Professor(name="Nour After", email="nour.after@example.com", phone="22 444 888")
db.add_all([long_program, short_program, nour])
db.flush()
tomorrow = today + timedelta(days=1)
running = ClassGroup(name="AS-RUN", program_id=long_program.id, professor_id=nour.id, professor_name=nour.name, status=ClassStatus.ONGOING,
                     start_date=datetime.combine(monthly.add_months(tomorrow, -1), dtime(8, 0)), total_weeks=8, start_time=dtime(8, 0),
                     end_time=dtime(10, 0), days_of_week="sat")
ending = ClassGroup(name="AS-END", program_id=short_program.id, professor_id=nour.id, professor_name=nour.name, status=ClassStatus.ONGOING,
                    start_date=datetime.combine(today - timedelta(days=21), dtime(8, 0)), total_weeks=4, start_time=dtime(8, 0),
                    end_time=dtime(10, 0), days_of_week="sat")
db.add_all([running, ending])
db.flush()


def sessions_of(group, days):
    found = []
    for number, day in enumerate(days, start=1):
        row = ClassSession(class_group_id=group.id, week_number=number, session_date=day, start_time=dtime(8, 0), end_time=dtime(10, 0),
                           topic=f"Séance {number}")
        db.add(row)
        found.append(row)
    db.flush()
    return found


run_sessions = sessions_of(running, [today - timedelta(days=21), today - timedelta(days=14), today - timedelta(days=7), today,
                                     tomorrow + timedelta(days=6), tomorrow + timedelta(days=13)])
end_sessions = sessions_of(ending, [today - timedelta(days=14), today - timedelta(days=7), today])


def person(name, email, program, group, paid, total=390.0, phone=None, answer=None):
    one = Candidate(full_name=name, email=email, phone=phone)
    db.add(one)
    db.flush()
    row = Registration(candidate_id=one.id, program_id=program.id, program_name=program.name, delivery_mode="online", total_amount=total,
                       total_price=total, paid_amount=paid, payment_status=PaymentStatus.PAID if paid >= total else PaymentStatus.PARTIAL,
                       status=RegistrationStatus.ASSIGNED, class_group_id=group.id, month_answer=answer)
    db.add(row)
    db.commit()
    return one, row


omar, omar_reg = person("Omar Monthly", "omar.monthly@example.com", long_program, running, 390.0)
yasser, yasser_reg = person("Yasser Continues", "yasser.continues@example.com", long_program, running, 390.0, answer="2:yes")
absent, absent_reg = person("Amel Absent", "amel.absent@example.com", long_program, running, 390.0, answer="2:yes")
lina, lina_reg = person("Lina Finished", "lina.finished@example.com", short_program, ending, 390.0, phone="98 222 333")
sara, sara_reg = person("Sara Owes", "sara.owes@example.com", short_program, ending, 200.0)
db.add(Attendance(class_group_id=running.id, session_id=run_sessions[3].id, registration_id=absent_reg.id, candidate_id=absent.id,
                  status="absent", marked_by="Nour After"))
db.commit()
check("the payment periods are read right: Omar's month 1 ends before tomorrow, Lina's program is over",
      after_sessions.paid_period(db, omar_reg)["case"] == "month" and after_sessions.paid_period(db, omar_reg)["number"] == 2
      and after_sessions.paid_period(db, lina_reg)["case"] == "end")

# ---- C. Switched on from the board (on from now), the past is never sent ----
for key in after_sessions.QR_KINDS:
    response = admin.post(f"/reminders/auto/{key}/switch", data={"on": "1"})
db.expire_all()
check("switched on from the board", all(email_templates.is_on(db, key) for key in after_sessions.QR_KINDS), where(response))
check("on from now: a session that ended before is not sent", not after_sessions._due(db, "session_qr", datetime.combine(today, dtime(10, 0)),
                                                                                        datetime.combine(today, dtime(23, 59)))
      or after_sessions.since(db, "session_qr") <= datetime.combine(today, dtime(10, 0)))
# As if they had been switched on three days ago.
after_sessions.mark_since(db, "sessions_done")
for row in db.query(FollowupSend).filter(FollowupSend.kind == "since").all():
    row.at = datetime.utcnow() - timedelta(days=3)
db.commit()

# ---- D. The pass ----
mails.clear()
done = after_sessions.tick(db, now=now)
db.expire_all()
check("one pass: what is due went (the copy's own classes may add theirs)", done["session_qr"] >= 4 and done["review_qr"] >= 2
      and done["certificate"] >= 1 and done["sessions_done"] >= 2, done)

# A rating after each session: who was there, today's sessions only (a week-old one is too old).
rated = {row.registration_id for row in db.query(SessionRating).all()}
check("a QR code to rate the session went to those who were there", {omar_reg.id, yasser_reg.id, lina_reg.id, sara_reg.id} <= rated
      and absent_reg.id not in rated, rated)
check("…for today's sessions only (a week-old one is not sent)", {row.session_id for row in db.query(SessionRating).filter(
    SessionRating.class_group_id.in_((running.id, ending.id))).all()} == {run_sessions[3].id, end_sessions[2].id})
mail = next(item for item in to(omar.email) if "comment s'est passée la séance" in item["subject"])
rating = db.query(SessionRating).filter(SessionRating.registration_id == omar_reg.id).one()
link = f"/rate/{rating.token}"
from app.services.settings_service import public_base_url

full_link = f"{public_base_url(db).rstrip('/')}{link}"
check("…the email shows the QR code picture (of their own link) and the link", full_link in mail["text"] and mail["inline"] and "cid:" in mail["html"]
      and email_files.read_bytes(mail["inline"][0]) == qr_codes.png(full_link), mail["text"][:400])

# The review QR after the last session.
mail = next(item for item in to(lina.email) if "votre avis en un scan" in item["subject"])
review = db.query(CandidateFeedback).filter(CandidateFeedback.registration_id == lina_reg.id).one()
check("after the last session: the QR code of their own review page", f"/opinion/{review.external_id}" in mail["text"] and mail["inline"]
      and review.status == "asked")
check("…the professor gets the class's review link to share", db.query(TeamMessage).filter(TeamMessage.person == f"professor:{nour.id}",
                                                                                            TeamMessage.body.like("La dernière séance de AS-END%")).count() >= 1)
check("…not after a session that is not the last", not any("votre avis en un scan" in item["subject"] for item in to(omar.email)))

# The certificate, once paid in full.
mail = next(item for item in to(lina.email) if item["subject"].startswith("Votre certificat"))
certificate = certificates.of_registration(db, lina_reg.id)
pdf = [file for file in mail["files"] if file.content_type == "application/pdf"]
check("the certificate went, its PDF attached", certificate is not None and pdf and (email_files.read_bytes(pdf[0]) or b"")[:4] == b"%PDF"
      and f"/certificate/{certificate.code}" in mail["text"])
check("…not to someone who still owes", certificates.of_registration(db, sara_reg.id) is None and not any(item["subject"].startswith("Votre certificat") for item in to(sara.email)))

# Sessions done: complete the payment, keep going.
mail = next(item for item in to(omar.email) if item["subject"].startswith("Bravo Omar"))
check("after the last paid session: bravo, what is left, the next sessions, the link to continue", "390 DT" in mail["text"]
      and "mois 2" in mail["text"] and "/month/" in mail["text"] and "4 séances" in mail["text"], mail["text"][:600])
check("…not to someone who already said they continue", not any(item["subject"].startswith("Bravo Yasser") for item in to(yasser.email)))
mail = next(item for item in to(sara.email) if item["subject"].startswith("Bravo Sara"))
check("at the end of the program, to someone who still owes: what is left and the certificate waiting", "190 DT" in mail["text"]
      and "certificat" in mail["text"], mail["text"][:500])
check("…not to someone who paid it all", not any(item["subject"].startswith("Bravo Lina") for item in to(lina.email)))

# Once each.
mails.clear()
again = after_sessions.tick(db, now=now)
check("a second pass sends nothing again", not any(again.values()) and not mails, (again, [item["subject"] for item in mails]))
# Paid: the certificate goes by itself.
sara_reg.paid_amount, sara_reg.payment_status = 390.0, PaymentStatus.PAID
db.commit()
later = after_sessions.tick(db, now=now + timedelta(hours=1))
db.expire_all()
check("once they pay, their certificate goes by itself", later["certificate"] == 1 and certificates.of_registration(db, sara_reg.id) is not None)

# ---- E. The pages: rating a session, checking a certificate, the class's page ----
page = visitor.get(link)
check("the rating page opens without signing in, with the stars", page.status_code == 200 and 'name="stars"' in page.text and "Omar" in page.text)
response = visitor.post(link, data={"stars": "4", "words": "Très clair, un peu rapide à la fin."})
db.expire_all()
check("…the rating is kept", response.status_code == 200 and "Merci" in response.text and db.get(SessionRating, rating.id).stars == 4)
check("…a wrong link says so", visitor.get("/rate/not-a-real-token-at-all").status_code == 404)
page = visitor.get(f"/certificate/{certificate.code}")
check("a certificate's QR code: genuine, with the name and the program", page.status_code == 200 and "Certificat authentique" in page.text
      and "Lina Finished" in page.text and "AS One Month" in page.text)
check("…an unknown code is not", visitor.get("/certificate/9A-XXXX-XXXX-XXXX").status_code == 404)
page = admin.get(f"/classes/{running.id}").text
check("the class's page shows each session's stars", 'id="session-ratings"' in page and "Très clair" in page)
page = admin.get(f"/classes/{ending.id}").text
check("…and its buttons: the review QR code, the certificates", f"/classes/{ending.id}/review-qr" in page and f"/classes/{ending.id}/certificates" in page)
mails.clear()
response = admin.post(f"/classes/{ending.id}/certificates")
check("the certificates from the class's page: each one once (nobody gets a second)", "0 certificates sent" in where(response) and not mails, where(response))

# ---- F. Timers, reset, reset all ----
response = admin.post("/reminders/auto/session_qr/timing", data={"value": "30", "unit": "minutes"})
db.expire_all()
check("the admin changes when it goes", timings.get(db, "session_qr").code == "30min", where(response))
response = admin.post("/reminders/auto/session_qr/reset")
db.expire_all()
check("reset: back as at first (15 minutes), still on as chosen", timings.get(db, "session_qr").code == "15min" and email_templates.is_on(db, "session_qr"),
      where(response))
page = admin.get("/reminders").text
check("a reset on every card: the professors' questions too", 'action="/reminders/auto/course_questions/reset"' in page
      and 'action="/reminders/auto/reset-all"' in page)
response = admin.post("/reminders/kinds/missed/setup", data={"channel": "email"})
from app.models.admin_reminder import AdminReminder

rule = db.query(AdminReminder).filter(AdminReminder.kind == "missed").order_by(AdminReminder.created_at.desc()).first()
admin.post(f"/reminders/{rule.id}/words", data={"subject": "Mon sujet à moi", "body": "Mon texte à moi, {first_name}."})
response = admin.post(f"/reminders/auto/rule-{rule.id}/reset")
db.expire_all()
rule = db.get(AdminReminder, rule.id)
check("an admin's own reminder: reset gives its kind's words back", rule.subject == reminder_kinds.get("missed")["subject"]
      and 'action="/reminders/auto/rule-' in admin.get("/reminders").text, where(response))
admin.post("/reminders/auto/payment_reminder/timing", data={"value": "3", "unit": "hours"})
admin.post("/reminders/auto/certificate/timing", data={"value": "1", "unit": "days"})
admin.post("/reminders/auto/review_qr/switch", data={"on": "0"})
response = admin.post("/reminders/auto/reset-all")
db.expire_all()
check("reset all: every timer back as at first", timings.get(db, "payment_reminder").code == "24h" and timings.get(db, "certificate").code == "2h",
      where(response))
check("…each one still on or off as chosen", email_templates.is_on(db, "session_qr") and not email_templates.is_on(db, "review_qr")
      and email_templates.is_on(db, "sessions_done"))

# ---- G. Translations ----
from app.services.translation_seed import MORE

check("in French and Arabic, by hand", tuple(MORE["After each session: rate it (QR code)"])[0] == "Après chaque séance : la noter (QR code)"
      and "Put every reminder back as at first" in MORE and "How each session went" in MORE and "Turn it on" in MORE)

check.done()
