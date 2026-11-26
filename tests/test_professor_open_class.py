"""A professor takes an open class from their space (services/class_takes.py), as Settings › Classes says: at once (the
admin is told, its candidates too), after the admin's approval, or not at all; only an open class of their programs that
fits their hours and absences. And a candidate who pays for a second program while following a class is always told
by email, with the clash of hours named when there is one. Runs on a COPY; sending is faked."""
from datetime import datetime, time as dtime, timedelta
from html.parser import HTMLParser
from urllib.parse import unquote_plus

import testenv

testenv.prepare("open_class")
check = testenv.Checks()

import app.main as main

main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import Candidate, ClassGroup, ClassStatus, Notification, Professor, Program, Registration, User, UserSession
from app.models.professor_absence import ProfessorAbsence
from app.models.registration import PaymentStatus, RegistrationStatus
from app.models.team_message import TeamMessage
from app.services import auth, class_takes, email_threads as et, enrollment_service as es, payment_service
from app.services.schedule_utils import format_days, local_now
from app.services.settings_service import get_settings

sent = []
et._attempt = lambda recipient, subject, text, *rest, **kw: (sent.append((recipient, subject, text)) or (None, False))
et.smtp_configured = lambda: True


def where(response):
    return unquote_plus(response.headers.get("location", ""))


db = SessionLocal()
db.query(UserSession).delete()
db.query(User).delete()
db.commit()
auth._admin_exists = False
auth.create_user(db, email="admin@test.local", name="Safa Admin", password="open-class-12", role=auth.ADMIN)
admin = TestClient(main.app, follow_redirects=False)
admin.post("/login", data={"email": "admin@test.local", "password": "open-class-12"})

used = {program_id for (program_id,) in db.query(ClassGroup.program_id).all()}
free_programs = [row for row in db.query(Program).order_by(Program.name).all() if row.id not in used]
program, other = free_programs[0], free_programs[1]
for row in db.query(Professor).all():                 # the copy's own professors stay out of the way
    row.is_available = False
settings = get_settings(db)
settings.auto_assign_professor = True
settings.auto_create_class_on_payment = True
db.commit()

first_day = local_now().date() + timedelta(days=12)
while first_day.weekday() != 6:                        # a Sunday
    first_day += timedelta(days=1)


def make_class(name, subject, start_at=dtime(9, 0), end_at=dtime(12, 0), day=first_day, professor=None, weeks=6, status=ClassStatus.NOT_STARTED):
    group = ClassGroup(name=name, program_id=subject.id, status=status, start_date=datetime.combine(day, start_at),
                       start_mode=es.START_FIXED_DATE, total_weeks=weeks, start_time=start_at, end_time=end_at,
                       days_of_week=format_days([day.weekday()]), capacity=20, max_capacity=20,
                       professor_id=professor.id if professor else None, professor_name=professor.name if professor else None)
    db.add(group)
    db.flush()
    return group


salma = Professor(name="Salma Ouverte", specialties=program.name, is_available=True, email="salma@example.com", phone="22 111 222")
bilel = Professor(name="Bilel Pris", specialties=program.name, is_available=True, email="bilel@example.com", phone="22 111 333")
wafa = Professor(name="Wafa Autre", specialties=other.name, is_available=True, email="wafa@example.com", phone="22 111 444")
db.add_all([salma, bilel, wafa])
db.flush()
open_one = make_class("OPEN-1", program)
make_class("BUSY-1", program, professor=bilel)          # Bilel teaches on Sundays from 9 to 12 already
db.commit()
for email, row in (("salma@test.local", salma), ("bilel@test.local", bilel), ("wafa@test.local", wafa)):
    auth.create_user(db, email=email, name=row.name, password="open-class-12", role=auth.PROFESSOR, professor_id=row.id)


def client(email):
    person = TestClient(main.app, follow_redirects=False)
    person.post("/login", data={"email": email, "password": "open-class-12"})
    return person


salma_c, bilel_c, wafa_c = client("salma@test.local"), client("bilel@test.local"), client("wafa@test.local")


def offered(professor):
    return [item["class"].id for item in class_takes.open_for(db, professor)]


# ======================================================================
# A. Who sees an open class
# ======================================================================
check("by default a professor takes an open class at once", class_takes.mode(db) == "now")
check("an available professor of its program, free at its hours, sees the open class", open_one.id in offered(salma))
page = salma_c.get("/teacher/space").text
check("...in their space, with “Take this class”", "Open classes you can take" in page and "OPEN-1" in page
      and f"/teacher/classes/{open_one.id}/take" in page and "Take this class" in page)
check("a professor already teaching at those hours does not see it", open_one.id not in offered(bilel))
check("a professor of another program does not see it", open_one.id not in offered(wafa)
      and "Open classes you can take" not in wafa_c.get("/teacher/space").text)
salma.is_available = False
db.commit()
check("a professor switched off as unavailable sees none", not offered(salma))
salma.is_available = True
away = ProfessorAbsence(professor_id=salma.id, absence_date=first_day, reason="Congé")
db.add(away)
db.commit()
check("a professor away on its first day does not see it", open_one.id not in offered(salma))
db.delete(away)
db.commit()
es.sync_class_lifecycle(db)
db.refresh(open_one)
check("an open class with nobody yet keeps waiting (the automatic pick needs a candidate)", open_one.professor_id is None)
check("the admin's view of a professor's space shows no take button", "Take this class" not in admin.get(f"/professors/{salma.id}").text)

# ======================================================================
# B. At once: the class is theirs, the admin and its candidates are told
# ======================================================================
rim = Candidate(full_name="Rim Ouverte", email="rim.open@example.com", phone="50 444 666")
db.add(rim)
db.flush()
db.add(Registration(candidate_id=rim.id, program_id=program.id, program_name=program.name, total_amount=390, total_price=390, paid_amount=390,
                    payment_status=PaymentStatus.PAID, status=RegistrationStatus.ASSIGNED, registration_date=datetime.utcnow(),
                    class_group_id=open_one.id))
db.commit()
response = bilel_c.post(f"/teacher/classes/{open_one.id}/take")
db.refresh(open_one)
check("a professor who cannot take it is refused, and it stays open", "no longer open to you" in where(response) and open_one.professor_id is None,
      where(response))
sent.clear()
response = salma_c.post(f"/teacher/classes/{open_one.id}/take")
db.refresh(open_one)
check("“Take this class”: it is theirs at once", open_one.professor_id == salma.id and open_one.professor_name == "Salma Ouverte"
      and "is your class now" in where(response), where(response))
note = db.query(Notification).filter(Notification.title == "Salma Ouverte took the class OPEN-1").first()
check("the admin is told, with the class's link", note is not None and note.action_url == f"/classes/{open_one.id}"
      and "from their space" in (note.message or ""), note and note.message)
check("its candidates are told who teaches them", any(recipient == "rim.open@example.com" for recipient, _subject, _text in sent),
      [recipient for recipient, _s, _t in sent])
page = salma_c.get("/teacher/space").text
check("it is among their classes now, no longer offered", "OPEN-1" in page and open_one.id not in offered(salma))
response = wafa_c.post(f"/teacher/classes/{open_one.id}/take")
check("once taken, nobody else can take it", "no longer open to you" in where(response))

# ======================================================================
# C. The admin approves each one
# ======================================================================
settings.professor_take_classes = "approve"
db.commit()
open_two = make_class("OPEN-2", program, dtime(14, 0), dtime(17, 0))
db.commit()
page = salma_c.get("/teacher/space").text
check("asked first: the button says so", "Ask to take it" in page and "the admin answers you" in page)
response = salma_c.post(f"/teacher/classes/{open_two.id}/take")
db.refresh(open_two)
row = db.query(class_takes.ClassTake).filter(class_takes.ClassTake.class_group_id == open_two.id).first()
check("the request waits for the admin, the class stays open", row is not None and row.status == "requested" and open_two.professor_id is None
      and "Sent to the admin" in where(response))
check("...the admin's bell has it, with its place", db.query(Notification).filter(Notification.category == "CLASS_TAKE",
                                                                                  Notification.action_url == f"/professors?take={row.id}#take-requests").count() == 1)
check("...their space says it waits", "Asked: waiting for the admin" in salma_c.get("/teacher/space").text)
salma_c.post(f"/teacher/classes/{open_two.id}/take")
check("asking twice makes one request", db.query(class_takes.ClassTake).filter(class_takes.ClassTake.class_group_id == open_two.id).count() == 1)
page = admin.get("/professors").text
check("Professors › Who teaches what: the request, Approve and Refuse", "Ask to take an open class" in page and "OPEN-2" in page
      and f"/professors/take-requests/{row.id}/approve" in page)
response = admin.post(f"/professors/take-requests/{row.id}/approve")
db.refresh(open_two)
db.refresh(row)
check("approved: the class is theirs", open_two.professor_id == salma.id and row.status == "approved" and "Approved" in where(response), where(response))
told = db.query(TeamMessage).filter(TeamMessage.person == f"professor:{salma.id}", TeamMessage.direction == "out").all()
check("...and they are told", any("OPEN-2" in (message.body or "") and "validé" in (message.body or "") for message in told))
check("...the bell's request closes", db.query(Notification).filter(Notification.action_url == f"/professors?take={row.id}#take-requests",
                                                                    Notification.status == "settled").count() == 1)

open_three = make_class("OPEN-3", program, dtime(18, 0), dtime(21, 0))
db.commit()
salma_c.post(f"/teacher/classes/{open_three.id}/take")
row = db.query(class_takes.ClassTake).filter(class_takes.ClassTake.class_group_id == open_three.id).first()
admin.post(f"/professors/take-requests/{row.id}/refuse", data={"note": "Pas cette fois"})
db.refresh(row)
db.refresh(open_three)
told = db.query(TeamMessage).filter(TeamMessage.person == f"professor:{salma.id}", TeamMessage.direction == "out").all()
check("refused: the class stays open, they are told with the word", row.status == "refused" and open_three.professor_id is None
      and any("Pas cette fois" in (message.body or "") for message in told))

open_four = make_class("OPEN-4", program, dtime(19, 0), dtime(20, 0), day=first_day + timedelta(days=1))
db.commit()
salma_c.post(f"/teacher/classes/{open_four.id}/take")
row = db.query(class_takes.ClassTake).filter(class_takes.ClassTake.class_group_id == open_four.id).first()
open_four.professor_id, open_four.professor_name = bilel.id, bilel.name    # the admin gave it to someone else meanwhile
db.commit()
waiting = class_takes.waiting(db)
db.refresh(row)
check("a class given to someone else meanwhile: its request closes by itself", row.status == "closed"
      and all(item["class"].id != open_four.id for item in waiting))
check("...and cannot be approved any more", class_takes.approve(db, row) is not None)

# ======================================================================
# D. Not at all
# ======================================================================
class FormFields(HTMLParser):
    """The fields of one form of a page, as the browser would send them."""

    def __init__(self, action):
        super().__init__()
        self.action, self.inside, self.data, self.select, self.area = action, False, {}, None, None

    def add(self, name, value):
        self.data.setdefault(name, []).append(value)

    def handle_starttag(self, tag, attrs):
        found = dict(attrs)
        if tag == "form":
            self.inside = found.get("action") == self.action
        elif not self.inside:
            return
        elif tag == "input" and found.get("name"):
            kind = (found.get("type") or "text").lower()
            if kind in ("checkbox", "radio"):
                if "checked" in found:
                    self.add(found["name"], found.get("value") or "on")
            elif kind not in ("submit", "button", "file"):
                self.add(found["name"], found.get("value") or "")
        elif tag == "select" and found.get("name"):
            self.select, self.chosen, self.first = found["name"], None, None
        elif tag == "option" and self.select:
            self.first = found.get("value", "") if self.first is None else self.first
            self.chosen = found.get("value", "") if "selected" in found else self.chosen
        elif tag == "textarea" and found.get("name"):
            self.area = found["name"]
            self.add(self.area, "")

    def handle_data(self, data):
        if self.inside and self.area:
            self.data[self.area][-1] += data

    def handle_endtag(self, tag):
        if tag == "form":
            self.inside = False
        elif tag == "select" and self.select:
            self.add(self.select, self.chosen if self.chosen is not None else self.first)
            self.select = None
        elif tag == "textarea":
            self.area = None


fields = FormFields("/settings/classes")
fields.feed(admin.get("/settings").text)
check("the Settings page has the choice, with the three ways", fields.data.get("professor_take_classes") == ["approve"], fields.data.get("professor_take_classes"))
fields.data["professor_take_classes"] = ["off"]
response = admin.post("/settings/classes", data=fields.data)
db.expire_all()
check("Settings › Classes keeps the choice", class_takes.mode(db) == "off", where(response))
check("off: nothing is offered", not offered(salma) and "Open classes you can take" not in salma_c.get("/teacher/space").text)
response = salma_c.post(f"/teacher/classes/{open_three.id}/take")
check("off: taking is refused", "Only the admin gives the classes" in where(response), where(response))
check("the Settings page has the choice", 'name="professor_take_classes"' in admin.get("/settings").text)
get_settings(db).professor_take_classes = "now"
db.commit()

# ======================================================================
# E. A second program whose hours clash: told by email, always
# ======================================================================
settings = get_settings(db)
settings.auto_create_class_on_payment = True          # (the form above left the switches it did not send off)
other.total_duration_days = 120
days, start, end = es.default_schedule(db, program, settings)
if not (days and start and end):
    program.class_session_time = None
    settings.default_session_days, settings.default_session_start_time, settings.default_session_end_time = "sun", "09:00", "12:00"
    db.commit()
    days, start, end = es.default_schedule(db, program, settings)
started = local_now().date() - timedelta(days=45)       # their second month: no calendar in the email
while started.weekday() not in days:
    started -= timedelta(days=1)
current = make_class("NOW-1", other, start, end, day=started, professor=wafa, weeks=17, status=ClassStatus.ONGOING)
current.days_of_week = format_days(days)
lina = Candidate(full_name="Lina Chevauche", email="lina.clash@example.com", phone="50 777 888")
db.add(lina)
db.flush()
db.add(Registration(candidate_id=lina.id, program_id=other.id, program_name=other.name, total_amount=390, total_price=390, paid_amount=390,
                    payment_status=PaymentStatus.PAID, status=RegistrationStatus.ASSIGNED, registration_date=datetime.utcnow() - timedelta(days=50),
                    class_group_id=current.id))
second = Registration(candidate_id=lina.id, program_id=program.id, program_name=program.name, total_amount=390, total_price=390,
                      paid_amount=0, payment_status=PaymentStatus.UNPAID, status=RegistrationStatus.PENDING, registration_date=datetime.utcnow())
db.add(second)
db.commit()
sent.clear()
payment_service.confirm_payment(db, second.id, 390, "cash")
db.refresh(second)
mails = [(subject, text) for recipient, subject, text in sent if recipient == "lina.clash@example.com"]
wait = [text for subject, text in mails if "après" in subject]
check("paid for a second program while following a class: placed after it", second.class_group_id is not None
      and second.class_group_id != current.id, second.class_group_id)
check("...and told by email, even after their first month", len(wait) == 1, [subject for subject, _t in mails])
check("...the email says the hours clash, with both schedules", wait and "Les horaires se chevauchent" in wait[0]
      and wait[0].count(f"{start:%H:%M}") >= 2, wait[0][:600] if wait else None)
check("...no calendar after the first month", wait and "/start/" not in wait[0])
check("hours_clash: both schedules in French", es.hours_clash(db, second, current) is not None)

calm = make_class("NOW-2", other, dtime(18, 0), dtime(20, 0), day=started + timedelta(days=2), professor=wafa, weeks=17,
                  status=ClassStatus.ONGOING)
sami = Candidate(full_name="Sami Sans Conflit", email="sami.calm@example.com", phone="50 777 999")
db.add(sami)
db.flush()
db.add(Registration(candidate_id=sami.id, program_id=other.id, program_name=other.name, total_amount=390, total_price=390, paid_amount=390,
                    payment_status=PaymentStatus.PAID, status=RegistrationStatus.ASSIGNED, registration_date=datetime.utcnow() - timedelta(days=50),
                    class_group_id=calm.id))
third = Registration(candidate_id=sami.id, program_id=program.id, program_name=program.name, total_amount=390, total_price=390,
                     paid_amount=0, payment_status=PaymentStatus.UNPAID, status=RegistrationStatus.PENDING, registration_date=datetime.utcnow())
db.add(third)
db.commit()
sent.clear()
payment_service.confirm_payment(db, third.id, 390, "cash")
wait = [text for recipient, subject, text in sent if recipient == "sami.calm@example.com" and "après" in subject]
check("hours that do not meet: still one program at a time, told without a clash", len(wait) == 1 and "se chevauchent" not in wait[0],
      [subject for recipient, subject, _t in sent if recipient == "sami.calm@example.com"])

db.close()
check.done()
