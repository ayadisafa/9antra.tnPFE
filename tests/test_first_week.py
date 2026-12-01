"""Every class starts in the first week of a month, on its first session day there (asked 2026-12-01), whoever sets
its start: the rule, the month the admin chooses (parameters, "Create a class"), enough candidates, days after creation,
"Start now" (only from the 1st to the 7th), the calendar, and a class on hold whose first week went by. A class that has
started keeps its dates. Runs on a COPY of the database; nothing leaves this machine."""
import json
import pathlib
import testenv
testenv.prepare("first_week")
check = testenv.Checks()

from datetime import date, datetime, time as dtime, timedelta
from urllib.parse import unquote_plus
import app.main as main
main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient
from app.database import SessionLocal
from app.models import Candidate, ClassGroup, ClassStatus, Professor, Program, Registration, User, UserSession
from app.models.registration import PaymentStatus, RegistrationStatus
from app.services import auth, class_views, email_assistant as ea, email_templates as tp, email_threads as et
from app.services import enrollment_service as es
from app.services.schedule_utils import format_days, local_now, parse_days
from app.services.translation_seed import MORE, SEED

et.send_email = lambda **kw: True
tp.send_email = lambda **kw: True
et.smtp_configured = lambda: True
ea.model_available = lambda: False
ea.llm_json = lambda *a, **k: None

db = SessionLocal()
db.query(UserSession).delete(); db.query(User).delete(); db.commit()
auth._admin_exists = False
auth.create_user(db, email="admin@test.local", name="Test Admin", password="first-week-1", role=auth.ADMIN)
admin = TestClient(main.app, follow_redirects=False)
admin.post("/login", data={"email": "admin@test.local", "password": "first-week-1"})


def where(response):
    return unquote_plus(response.headers.get("location", ""))


def by_name(name):
    db.expire_all()
    return db.query(ClassGroup).filter(ClassGroup.name == name).first()


SAT, SUN, MON = 5, 6, 0
today = local_now().date()
python = db.query(Program).filter(Program.name == "Python").first()
amira = db.query(Professor).filter(Professor.name == "amira").first()
check("0 the baseline has Python and amira, who teaches it", python is not None and amira is not None and es.teaches(amira, python))

# ---- A. The dates ----
check("A1 on or after a Tuesday 1st: that week's Saturday", es.first_week_on_or_after(date(2026, 12, 1), [SAT]) == date(2026, 12, 5))
check("A2 a Sunday 6th with Saturdays only: next month's first Saturday", es.first_week_on_or_after(date(2026, 12, 6), [SAT]) == date(2027, 1, 2))
check("A3 a Sunday 6th that is a session day stays", es.first_week_on_or_after(date(2026, 12, 6), [SAT, SUN]) == date(2026, 12, 6))
check("A4 mid-month: the next month's first week", es.first_week_on_or_after(date(2026, 12, 18), [SAT]) == date(2027, 1, 2)
      and es.first_week_on_or_after(date(2026, 12, 30), [SAT]) == date(2027, 1, 2))
check("A5 a day chosen mid-month keeps its month while its first week is ahead",
      es.first_week_start(date(2026, 12, 20), [SAT], date(2026, 12, 1)) == date(2026, 12, 5))
check("A6 ...and takes the coming first week once it went by", es.first_week_start(date(2026, 12, 20), [SAT], date(2026, 12, 10)) == date(2027, 1, 2))
check("A7 a month (its 1st) gives its first session day", es.first_week_start(date(2027, 1, 1), [MON], date(2026, 12, 1)) == date(2027, 1, 4))
check("A8 a month already past gives the coming first week", es.first_week_start(date(2026, 10, 1), [SAT], date(2026, 12, 1)) == date(2026, 12, 5))
months = es.start_months([SAT], 12, date(2026, 12, 1))
check("A9 the months offered start with the coming first week, one each", [m["value"] for m in months[:3]] == ["2026-12", "2027-01", "2027-02"]
      and len({m["value"] for m in months}) == 12, [m["value"] for m in months[:3]])
check("A10 each month offered starts in its first week, on a session day", all(m["day"].day <= 7 and m["day"].weekday() == SAT for m in months))
check("A11 their names", months[0]["label"] == "December 2026" and months[1]["label"] == "January 2027", months[0]["label"])
check("A12 the days given change the first session day", es.start_months([MON, 2], 1, date(2026, 12, 1))[0]["day"] == date(2026, 12, 2))
check("A13 once the first week went by, the current month is not offered", es.start_months([SAT], 2, date(2026, 12, 8))[0]["value"] == "2027-01")
check("A14 a form's month or day is read", es.chosen_start("2027-03") == date(2027, 3, 1) and es.chosen_start("2027-03-17") == date(2027, 3, 17)
      and es.chosen_start("") is None)
try:
    es.chosen_start("March")
    check("A15 something else is refused in plain words", False)
except ValueError as exc:
    check("A15 something else is refused in plain words", "month" in str(exc), str(exc))
check("A16 the first week is the first seven days", es.in_first_week(date(2027, 1, 7)) and not es.in_first_week(date(2027, 1, 8)))

# ---- B. A class made by the application or the admin ----
days = es.default_schedule(db, python, es.get_settings(db))[0]
ruled = es.create_class(db, python, pick_professor=False)
db.commit()
check("B1 by the rule: the first week of a month, never in the past", ruled.start_date.date().day <= 7 and ruled.start_date.date() >= today
      and ruled.start_mode == "next_month", ruled.start_date)
mid = (today.replace(day=1) + timedelta(days=40)).replace(day=20)          # the 20th of a month to come
chosen = es.create_class(db, python, pick_professor=False, start_date=mid)
db.commit()
check("B2 a mid-month day chosen by the admin: that month's first session day", chosen.start_date.date() == es.first_week_start(mid, days, today)
      and chosen.start_date.date().month == mid.month and chosen.start_date.date().day <= 7 and chosen.start_mode == "fixed_date", chosen.start_date)
after = es.create_class(db, python, pick_professor=False, start_date=mid, rule_date=True, auto_created=True)
db.commit()
check("B3 a date the rules give is never moved earlier", after.start_date.date() == es.first_week_on_or_after(mid, days)
      and after.start_date.date() >= mid and after.start_date.date().day <= 7, after.start_date)
kept = es.create_class(db, python, pick_professor=False, start_date=mid, exact=True)
db.commit()
check("B4 the sample centre's classes keep the dates its tests need", kept.start_date.date() == mid)
check("B5 the sample centre asks for that", "exact=True" in pathlib.Path(testenv.PROJECT, "app", "services", "sandbox_world.py").read_text(encoding="utf-8"))
made_here = {ruled.name, chosen.name, after.name, kept.name}

# ---- C. "Create a class": a month ----
person = Candidate(full_name="Wafa Mois", email="wafa.firstweek@example.com", phone="50 222 333"); db.add(person); db.flush()
waiting = Registration(candidate_id=person.id, program_id=python.id, program_name=python.name, delivery_mode="online", total_amount=390,
                       total_price=390, paid_amount=390, payment_status=PaymentStatus.PAID, status=RegistrationStatus.PENDING,
                       registration_date=datetime.utcnow())
db.add(waiting); db.commit()
page = admin.get("/classes/?tab=classes").text
offered = es.start_month_choices(db)
check("C1 the classes page offers a start month, not a day", 'name="start_date" id="nc-start"' in page and "Start month" in page
      and f'value="{offered[1]["value"]}"' in page and 'id="nc-start" type="date"' not in page)
check("C2 ...with the rule first", "The first week of next month" in page)
dash = admin.get("/").text
check("C3 the dashboard's “Create a class” too", 'id="cc-start"' in dash and f'value="{offered[1]["value"]}"' in dash and 'id="cc-start" type="date"' not in dash)
before = {group.id for group in db.query(ClassGroup.id).all()}
answer = admin.post("/classes/create", data={"program_id": python.id, "professor_id": "", "start_date": offered[1]["value"],
                                             "days_of_week": "sat", "start_time": "09:00", "end_time": "12:00"})
db.expire_all()
new = [group for group in db.query(ClassGroup).all() if group.id not in before]
check("C4 the class is made", answer.status_code == 303 and len(new) == 1, f"{answer.status_code} {where(answer)}")
want = es.first_week_start(es.chosen_start(offered[1]["value"]), [SAT], today)
check("C5 on the first session day of that month's first week", bool(new) and new[0].start_date.date() == want, new and (new[0].start_date, want))

# ---- D. The class's parameters ----
group = new[0] if new else None
form = admin.get(f"/classes/{group.id}/parameters-form").text
check("D1 a class not started: the rule, a month I choose, enough candidates", "In the first week of the next month" in form
      and "In the first week of a month I choose" in form and 'name="start_month"' in form and "When enough candidates are enrolled" in form)
check("D2 no day to type, no days-after-creation choice", 'name="fixed_start_date" type="date"' not in form
      and "A number of days after it was created" not in form)
check("D3 the month it starts in is the one chosen in the list", f'value="{want:%Y-%m}" selected' in form, want)
check("D4 the first session day is shown under the list", "data-month-day" in form and "First session" in form)
whole = admin.get(f"/classes/{group.id}").text
check("D4b the class's own page offers the same months (its Parameters tab)", f'value="{want:%Y-%m}" selected' in whole
      and whole.count('<select name="start_month"') == 1 and f'value="{es.start_months(parse_days(group.days_of_week), 2, today)[1]["value"]}"' in whole,
      (whole.count('name="start_month"'), f'value="{want:%Y-%m}" selected' in whole, group.start_mode,
       whole[whole.find('name="start_month"'):whole.find('name="start_month"') + 300]))


def save(class_group, **changes):
    fields = {"name": class_group.name, "professor_id": class_group.professor_id or "", "capacity": "30", "total_weeks": str(class_group.total_weeks or 12),
              "start_mode": class_group.start_mode, "min_students_to_start": "1", "min_start_notice_days": "3", "start_delay_days": "10",
              "days": (format_days(parse_days(class_group.days_of_week)) or "sat").split(","), "start_time": "09:00", "end_time": "12:00",
              "reminder_days": "7,3,1", "room": class_group.room or ""}
    fields.update(changes)
    return admin.post(f"/classes/{class_group.id}/parameters", data=fields)


third = es.start_months(parse_days(group.days_of_week), 4, today)[2]
answer = save(group, start_mode="fixed_date", start_month=third["value"])
group = by_name(group.name)
check("D5 a month chosen: its first session day", answer.status_code == 303 and group.start_date.date() == third["day"]
      and group.start_mode == "fixed_date", f"{where(answer)} {group.start_date}")
typed = (third["day"].replace(day=1) + timedelta(days=45)).replace(day=18)
answer = save(group, start_mode="fixed_date", fixed_start_date=typed.isoformat())
group = by_name(group.name)
check("D6 a day typed mid-month (an older form): that month's first week", group.start_date.date() == es.first_week_start(typed, [SAT], today)
      and group.start_date.date().day <= 7 and group.start_date.date().month == typed.month, group.start_date)
answer = save(group, start_mode="fixed_date", days=["sun"], start_month=third["value"])
group = by_name(group.name)
check("D7 other session days: the first of them in that first week", group.start_date.date() == es.first_week_start(date.fromisoformat(third["value"] + "-01"), [SUN], today)
      and group.start_date.date().weekday() == SUN, group.start_date)
check("D8 its label says so", class_views.start_rule_label(group) == "Starts in the first week of the month you chose")
answer = save(group, start_mode="fixed_date", start_month="someday")
check("D9 a month that is none is refused, nothing changed", "Choose the month the class starts in." in where(answer)
      and by_name(group.name).start_date == group.start_date, where(answer))

running = db.query(ClassGroup).filter(ClassGroup.status == ClassStatus.ONGOING, ClassGroup.start_date.isnot(None)).first()
if running is not None:
    started = running.start_date
    form = admin.get(f"/classes/{running.id}/parameters-form").text
    check("D10 a class that started shows the day it started, nothing to choose", "It started on" in form and 'name="start_month"' not in form)
    answer = save(running, start_mode=running.start_mode or "fixed_date", fixed_start_date=started.date().isoformat(), room="Salle 9",
                  days=(format_days(parse_days(running.days_of_week)) or "sat").split(","),
                  start_time=f"{running.start_time:%H:%M}" if running.start_time else "09:00",
                  end_time=f"{running.end_time:%H:%M}" if running.end_time else "12:00")
    again = by_name(running.name)
    check("D11 saving it keeps its own start, even mid-month", answer.status_code == 303 and again.start_date.date() == started.date()
          and again.room == "Salle 9", f"{where(answer)} {again.start_date} {started}")
else:
    check("D10 the baseline has a running class", False)

# ---- E. "Start now" ----
ready = ClassGroup(name="FW-READY", program_id=python.id, professor_id=amira.id, professor_name=amira.name, status=ClassStatus.NOT_STARTED,
                   start_date=datetime.combine(es.first_week_on_or_after(today + timedelta(days=1), [SAT]), dtime(9, 0)), total_weeks=8,
                   start_time=dtime(9, 0), end_time=dtime(12, 0), days_of_week="sat", start_mode="next_month", capacity=10, max_capacity=10)
db.add(ready); db.flush()
waiting.class_group_id, waiting.status = ready.id, RegistrationStatus.ASSIGNED
db.commit()
saved_es, saved_views = es.in_first_week, class_views.in_first_week
es.in_first_week = class_views.in_first_week = lambda day: False
page = admin.get(f"/classes/{ready.id}").text
check("E1 after the 7th the button is greyed, saying why", "works from the 1st to the 7th" in page and f'/classes/{ready.id}/start-now' not in page)
answer = admin.post(f"/classes/{ready.id}/start-now")
check("E2 ...and the server refuses too", es.START_NOW_FIRST_WEEK in where(answer) and by_name("FW-READY").status == ClassStatus.NOT_STARTED, where(answer))
es.in_first_week = class_views.in_first_week = lambda day: True
page = admin.get(f"/classes/{ready.id}").text
check("E3 from the 1st to the 7th the button is there", f'/classes/{ready.id}/start-now' in page)
answer = admin.post(f"/classes/{ready.id}/start-now")
check("E4 ...and starts it today", "Class started" in where(answer) and by_name("FW-READY").status == ClassStatus.ONGOING, where(answer))
es.in_first_week, class_views.in_first_week = saved_es, saved_views

# ---- F. Enough candidates, days after creation ----
enough = ClassGroup(name="FW-ENOUGH", program_id=python.id, professor_id=amira.id, professor_name=amira.name, status=ClassStatus.NOT_STARTED,
                    start_date=None, total_weeks=8, start_time=dtime(9, 0), end_time=dtime(12, 0), days_of_week="sat", start_mode="min_enrollment",
                    min_students_to_start=1, min_start_notice_days=3, capacity=10, max_capacity=10)
db.add(enough); db.flush()
other = Candidate(full_name="Sami Assez", email="sami.firstweek@example.com", phone="50 444 555"); db.add(other); db.flush()
db.add(Registration(candidate_id=other.id, program_id=python.id, program_name=python.name, delivery_mode="online", total_amount=390, total_price=390,
                    paid_amount=390, payment_status=PaymentStatus.PAID, status=RegistrationStatus.ASSIGNED, registration_date=datetime.utcnow(),
                    class_group_id=enough.id))
db.commit()
es.schedule_by_enrollment(db, enough)
db.commit()
enough = by_name("FW-ENOUGH")
check("F1 enough candidates: the first week of a month after the notice", enough.start_date is not None and enough.start_date.date().day <= 7
      and enough.start_date.date() >= today + timedelta(days=3)
      and enough.start_date.date() == es.first_week_on_or_after(today + timedelta(days=3), [SAT]), enough.start_date)
check("F2 its label says so", class_views.start_rule_label(enough) == "Starts when 1 candidates are enrolled, in the first week of a month")
enough.start_mode, enough.start_delay_days, enough.created_at = "days_after_creation", 12, datetime.utcnow()
check("F3 days after creation: the first week on or after", es.planned_start_after_days(enough).date() == es.first_week_on_or_after(today + timedelta(days=12), [SAT]))
db.rollback()

# ---- G. Every pass: a start outside the first week moves ----
running_before = {group.id: group.start_date for group in db.query(ClassGroup).filter(ClassGroup.status != ClassStatus.NOT_STARTED).all()}
far = (today.replace(day=1) + timedelta(days=70)).replace(day=17)
mine = ClassGroup(name="FW-MINE", program_id=python.id, professor_id=None, professor_name="amira", status=ClassStatus.NOT_STARTED,
                  start_date=datetime.combine(far, dtime(9, 0)), total_weeks=8, start_time=dtime(9, 0), end_time=dtime(12, 0), days_of_week="sat",
                  start_mode="fixed_date", auto_created=False, capacity=10, max_capacity=10)
held_day = today - timedelta(days=40)
held = ClassGroup(name="FW-HELD", program_id=python.id, professor_id=None, professor_name=None, status=ClassStatus.NOT_STARTED,
                  start_date=datetime.combine(held_day.replace(day=3), dtime(9, 0)), total_weeks=8, start_time=dtime(9, 0), end_time=dtime(12, 0),
                  days_of_week="sat", start_mode="next_month", auto_created=True, capacity=10, max_capacity=10)
came = ClassGroup(name="FW-CAME", program_id=python.id, professor_id=amira.id, professor_name=amira.name, status=ClassStatus.NOT_STARTED,
                  start_date=datetime.combine(held_day.replace(day=17), dtime(9, 0)), total_weeks=8, start_time=dtime(9, 0), end_time=dtime(12, 0),
                  days_of_week="sat", start_mode="fixed_date", auto_created=False, capacity=10, max_capacity=10)
db.add_all([mine, held, came]); db.flush()
third_person = Candidate(full_name="Rania Venue", email="rania.firstweek@example.com", phone="50 666 777"); db.add(third_person); db.flush()
db.add(Registration(candidate_id=third_person.id, program_id=python.id, program_name=python.name, delivery_mode="online", total_amount=390,
                    total_price=390, paid_amount=390, payment_status=PaymentStatus.PAID, status=RegistrationStatus.ASSIGNED,
                    registration_date=datetime.utcnow(), class_group_id=came.id))
db.commit()
moved = es.align_auto_classes(db)
mine, held = by_name("FW-MINE"), by_name("FW-HELD")
check("G0 a class whose day came with nothing holding it is running, not moved (its status follows)", "FW-CAME" not in moved
      and by_name("FW-CAME").start_date.date() == held_day.replace(day=17), by_name("FW-CAME").start_date)
check("G1 a mid-month date the admin chose moves to the first week after it", "FW-MINE" in moved
      and mine.start_date.date() == es.first_week_on_or_after(far, [SAT]) and mine.start_date.date() > far, mine.start_date)
check("G2 ...and stays the admin's choice", mine.start_mode == "fixed_date")
check("G3 a class on hold whose first week went by moves to the coming first week", "FW-HELD" in moved
      and held.start_date.date() == es.first_week_on_or_after(today, [SAT]), held.start_date)
check("G4 classes that started keep their dates", all(by_name(g.name).start_date == running_before[g.id]
                                                      for g in db.query(ClassGroup).filter(ClassGroup.id.in_(list(running_before))).all()))
check("G5 done once", es.align_auto_classes(db) == [])

# ---- H. The calendar ----
answer = admin.post(f"/classes/{mine.id}/calendar-move", json={"start": f"{far.replace(day=24):%Y-%m-%d}T10:00:00"})
mine = by_name("FW-MINE")
check("H1 a class dropped on a day mid-month starts in that month's first week", answer.status_code == 200
      and mine.start_date.date() == es.first_week_start(far.replace(day=24), [SAT], today) and mine.start_date.time() == dtime(10, 0), mine.start_date)

# ---- I. Words, in three languages ----
NEW = ["Every class starts in the first week of a month: “Start now” works from the 1st to the 7th.", "Choose the month the class starts in.",
       "in the first week of a month", "Starts in the first week of the month you chose", "Starts in the first week of a month",
       "Every class starts in the first week of a month, on its first session day: the next month's, or the month you choose for one class. "
       "Once it has started, only you can add a candidate to it.", "It started on",
       "Every class starts in the first week of a month, on its first session day there.", "In the first week of a month I choose",
       "Start month", "It then starts in the first week of a month, once those days are over.", "The first week of next month",
       "For one class you can choose another month in its parameters: it still starts in that month's first week."]
words = {**SEED, **MORE}
missing = [text for text in NEW if text not in words or not all(words[text])]
check("I1 every new text has its French and Arabic", not missing, missing)
admin.post("/language", data={"lang": "fr"})
page = admin.get(f"/classes/{mine.id}/parameters-form")
check("I2 the parameters open in French", page.status_code == 200)
listed = page.text           # FW-MINE has not started: its month list
check("I2b the months are written in French by the server (the page's translator leaves “May” alone)", ">mai 20" in listed
      and ">janvier 20" in listed and ">May 20" not in listed and "data-no-i18n>décembre 20" in listed,
      (">mai 20" in listed, ">janvier 20" in listed, ">May 20" in listed, listed[listed.find('name="start_month"'):listed.find('name="start_month"') + 300]))
admin.post("/language", data={"lang": "en"})
from app.services import test_book
news = next((item for item in test_book.NEWS if any(entry["key"] == "new:first-week-month" for entry in item["items"])), None)
keys = [item["key"] for item in (news or {}).get("items", [])]
check("I3 What's new has the three tests", keys == ["new:first-week-month", "new:first-week-add", "new:first-week-start-now"], keys)
check("I4 ...each in three languages", news is not None and all(all(item["title"][lang] and item["expect"][lang] and all(step[lang] for step in item["steps"])
                                                                    for lang in ("en", "fr", "ar")) for item in news["items"]))
settings_page = admin.get("/settings").text
check("I5 Settings says another month, never another day", "For one class you can choose another month" in settings_page
      and "Another date only when you choose it" not in settings_page)

check.done()
