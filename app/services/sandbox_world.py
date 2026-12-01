"""The sample centre of the test copy (services/sandbox.py): what every test of the Control room needs, ready.

Three programs with their weeks (Python 3 months, DevOps and Marketing Digital 2 months), three professors (one signs
in), one team member who may only look at Payments, and classes in every state, dated from today so that what the
application does by itself is due now or soon:

    Python, running        first month; its next session is tomorrow (the reminder of the day before)
    Python, online         running; today's session starts in about 50 minutes (each candidate's own link)
    Python, starting soon  starts in 7 days (the countdown email)
    DevOps, running        in its second month (a month to pay)
    Marketing, ended       its last session was yesterday (the opinion, the certificate, the payment to complete)

and candidates at every step: paid and in a class, in their first month with a second program waiting for its payment,
absent at a session, registered yesterday and not paid (the one payment reminder), waiting for their class to start,
following online, owing a month, finished. Week 1 of the running Python class has the professor's notes, a course file
(not shared with candidates until the admin allows it) and its questions, sent. Two people who are not registered yet
can write too. Everything is made with the application's own functions, so it behaves as the real data does.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
from datetime import datetime, time, timedelta

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

PASSWORDS = {"professor": "nour-test-copy", "member": "ines-test-copy"}

PROGRAMS = (
    {"key": "python", "name": "Python", "days": 90, "online": 390.0, "onsite": 490.0, "hours": 6,
     "about": "Apprendre à programmer en Python, des bases aux projets : variables, conditions, boucles, fonctions, fichiers, objets.",
     "levels": [("Les bases", ["Variables et types", "Conditions et boucles", "Fonctions", "Listes, tuples et dictionnaires",
                               "Fichiers et erreurs", "Modules et paquets"]),
                ("Aller plus loin", ["Programmation objet", "Héritage", "Tests", "Bases de données", "API web", "Projet final"])]},
    {"key": "devops", "name": "DevOps", "days": 60, "online": 450.0, "onsite": 550.0, "hours": 6,
     "about": "Livrer vite et sans casse : Linux, Git, Docker, intégration continue, déploiement et supervision.",
     "levels": [("Les outils", ["Linux en ligne de commande", "Git et les branches", "Docker", "Docker Compose"]),
                ("La chaîne", ["Intégration continue", "Déploiement", "Kubernetes", "Supervision"])]},
    {"key": "marketing", "name": "Marketing Digital", "days": 60, "online": 350.0, "onsite": 450.0, "hours": 4,
     "about": "Faire connaître une marque en ligne : réseaux sociaux, contenu, publicité, emailing et mesure.",
     "levels": [("Les bases", ["Stratégie digitale", "Réseaux sociaux", "Contenu", "Référencement"]),
                ("Les campagnes", ["Publicité en ligne", "Emailing", "Mesure et analyse", "Projet de campagne"])]},
)
PROFESSORS = (
    {"key": "nour", "name": "Nour Ben Salah", "teaches": "Python, DevOps", "email": "nour@test-copy.local", "phone": "+216 29 000 101"},
    {"key": "sami", "name": "Sami Trabelsi", "teaches": "Marketing Digital", "email": "sami@test-copy.local", "phone": "+216 29 000 102"},
    {"key": "amel", "name": "Amel Jaziri", "teaches": "Python", "email": "amel@test-copy.local", "phone": "+216 29 000 103"},
)
WEEK_ONE_NOTES = ("Une variable garde une valeur sous un nom : age = 20. Python devine son type tout seul. "
                  "Une liste se modifie : on peut ajouter ou retirer des éléments avec append et remove. "
                  "Un tuple ne change plus une fois créé : il est plus rapide et peut servir de clé de dictionnaire.")
WEEK_ONE_FILE = ("Semaine 1 - Variables et types\n\n" + WEEK_ONE_NOTES + "\n\nLes types de base : int, float, str, bool. "
                 "La fonction type() dit le type d'une valeur. input() lit ce que l'on tape, toujours comme du texte : "
                 "int(input()) le change en nombre.\n")
WEEK_ONE_QUESTIONS = (
    ("Que garde une variable ?", ["Une valeur sous un nom", "Un fichier", "Une boucle", "Un module"], 0),
    ("Quelle structure peut-on modifier après l'avoir créée ?", ["Un tuple", "Une liste", "Une chaîne", "Un nombre"], 1),
    ("Que renvoie input() ?", ["Un nombre", "Une liste", "Du texte", "Rien"], 2),
    ("Quel type a la valeur 3.5 ?", ["int", "str", "bool", "float"], 3),
)


def _accounts_from_real(db: Session) -> int:
    """The admins of the real application, so the same password opens the copy (nothing else is taken from it)."""
    from app.models import User

    source = os.getenv("TEST_COPY_ACCOUNTS_FROM") or ""
    if not source or not os.path.exists(source):
        return 0
    copied = 0
    with sqlite3.connect(f"file:{source.replace(os.sep, '/')}?mode=ro", uri=True) as real:
        rows = real.execute("SELECT email, name, password_hash FROM users WHERE role = 'admin' AND is_active = 1").fetchall()
    for address, name, password_hash in rows:
        if db.query(User.id).filter(User.email == address).first() is None:
            db.add(User(email=address, name=name, password_hash=password_hash, role="admin"))
            copied += 1
    db.flush()
    return copied


def _settings(db: Session) -> None:
    from app.services import sandbox
    from app.services.settings_service import get_settings

    settings = get_settings(db)
    values = {
        "centre_phone": "+216 70 000 000", "centre_whatsapp": "+216 29 000 000", "centre_email": f"contact@{sandbox.DOMAIN}",
        "centre_address": "Rue du Lac Biwa, Les Berges du Lac, Tunis",
        "centre_ribs": "RIB d'essai : 08 006 0000000000 00 (Banque de test)",
        "public_base_url": os.getenv("PUBLIC_BASE_URL") or f"http://127.0.0.1:{sandbox.PORT}",
        "email_auto_reply_mode": "auto", "whatsapp_auto_reply": "auto", "auto_create_class_on_payment": True,
        "next_class_gap_days": 10, "payment_reminder_hours": 24, "month_remind_days": 5, "month_grace_days": 3,
    }
    for name, value in values.items():
        if hasattr(settings, name):
            setattr(settings, name, value)
    db.flush()


def _programs(db: Session) -> dict:
    from app.models import Program
    from app.models.program import ProgramLevel, WeeklyCurriculum

    made = {}
    for spec in PROGRAMS:
        program = Program(name=spec["name"], description=spec["about"], total_duration_days=spec["days"], price_online=spec["online"],
                          price_onsite=spec["onsite"], hours_per_week=spec["hours"], is_approved=True)
        db.add(program)
        db.flush()
        number = 0
        for order, (title, topics) in enumerate(spec["levels"], 1):
            level = ProgramLevel(program_id=program.id, level_order=order, title=title)
            db.add(level)
            db.flush()
            for topic in topics:
                number += 1
                db.add(WeeklyCurriculum(level_id=level.id, week_number=number, topic_title=topic,
                                        learning_objectives=f"Comprendre et pratiquer : {topic.lower()}."))
        db.flush()
        made[spec["key"]] = program
    return made


def _professors(db: Session) -> dict:
    from app.models import Professor

    made = {}
    for spec in PROFESSORS:
        professor = Professor(name=spec["name"], specialties=spec["teaches"], email=spec["email"], phone=spec["phone"], is_available=True)
        db.add(professor)
        made[spec["key"]] = professor
    db.flush()
    return made


def _logins(db: Session, nour) -> None:
    from app.models import User
    from app.services import auth, sandbox

    for address, name, password, role, professor_id, permissions in (
            (nour.email, nour.name, PASSWORDS["professor"], auth.PROFESSOR, nour.id, None),
            (f"ines@{sandbox.DOMAIN}", "Ines Team", PASSWORDS["member"], auth.STAFF, None, {"payments": "view"})):
        if db.query(User.id).filter(User.email == address).first() is None:
            user = auth.create_user(db, email=address, name=name, password=password, role=role, professor_id=professor_id)
            if permissions:
                user.permissions = json.dumps(permissions)
                user.phone = "+216 29 000 150"
    db.flush()


def _class(db: Session, program, professor, start, starts_at: time, ends_at: time, *, online: bool = False):
    from app.services import enrollment_service
    from app.services.schedule_utils import format_days

    group = enrollment_service.create_class(db, program, professor=professor, pick_professor=False, start_date=start, exact=True,
                                            days_of_week=format_days([start.weekday()]), start_time=starts_at, end_time=ends_at)
    if online:
        group.delivery_mode = "online"
    db.flush()
    return group


def _person(db: Session, name: str, key: str, phone: str, city: str):
    from app.models import Candidate
    from app.services import sandbox

    candidate = Candidate(full_name=name, email=f"{key}@{sandbox.DOMAIN}", phone=phone, city=city, preferred_language="fr")
    db.add(candidate)
    db.flush()
    return candidate


def _registration(db: Session, candidate, program, *, paid: bool, when: datetime, mode: str = "online"):
    from app.models.payment import Payment
    from app.models.registration import PaymentStatus, Registration, RegistrationStatus

    price = program.price_online if mode == "online" else program.price_onsite
    registration = Registration(candidate_id=candidate.id, program_id=program.id, program_name=program.name, delivery_mode=mode,
                                total_amount=price, total_price=price, paid_amount=price if paid else 0.0, months_counted=1,
                                payment_status=PaymentStatus.PAID if paid else PaymentStatus.UNPAID, status=RegistrationStatus.PENDING,
                                registration_date=when, month_price=price)
    db.add(registration)
    db.flush()
    if paid:
        db.add(Payment(registration_id=registration.id, amount=price, payment_method="Virement", payment_date=when + timedelta(hours=2)))
        registration.reminder_sent_at = None
    db.flush()
    return registration


def build(db: Session) -> dict:
    """The whole sample centre, made now. Returns what was made, for the page."""
    from app.models.course_material import ClassMaterial, ClassWeek, WeekQuestion
    from app.models.user import Attendance
    from app.services import course_materials, enrollment_service, level_check, sandbox, weekly_questions
    from app.services.schedule_utils import local_now

    from app.services.settings_service import get_settings

    now = local_now()
    today = now.date()
    get_settings(db)                    # made first, in its own transaction: nothing else is being written yet
    db.commit()
    _settings(db)
    admins = _accounts_from_real(db)
    db.commit()
    programs = _programs(db)
    teachers = _professors(db)
    db.commit()
    _logins(db, teachers["nour"])
    db.commit()

    soon_at = (now + timedelta(minutes=50)).replace(second=0, microsecond=0)
    soon_at = soon_at.replace(minute=soon_at.minute - soon_at.minute % 5)
    live_start = min(soon_at.time(), time(22, 0))
    live_end = (datetime.combine(today, live_start) + timedelta(minutes=90)).time() if live_start < time(22, 0) else time(23, 30)
    classes = {
        "py_run": _class(db, programs["python"], teachers["nour"], today - timedelta(days=6), time(18, 0), time(21, 0)),
        "py_live": _class(db, programs["python"], teachers["amel"], today - timedelta(days=7), live_start, live_end, online=True),
        "py_soon": _class(db, programs["python"], teachers["nour"], today + timedelta(days=7), time(9, 0), time(12, 0)),
        "dv_run": _class(db, programs["devops"], teachers["nour"], today - timedelta(days=40), time(14, 0), time(17, 0)),
        "mk_done": _class(db, programs["marketing"], teachers["sami"], today - timedelta(days=50), time(10, 0), time(13, 0)),
        # Open, waiting for a professor, nobody in it yet: Nour (DevOps, free at those hours) can take it from My space.
        "dv_open": _class(db, programs["devops"], None, today + timedelta(days=21), time(18, 0), time(21, 0)),
    }
    db.commit()

    # Who is where (each with an email and a WhatsApp number of the test copy).
    people = {}

    def placed(key, name, phone, city, program, group, when, mode="online"):
        candidate = _person(db, name, key, phone, city)
        registration = _registration(db, candidate, programs[program], paid=True, when=when, mode=mode)
        enrollment_service._attach(db, registration, classes[group], now)
        people[key] = (candidate, registration)
        return registration

    placed("lina", "Lina Mansour", "+216 29 000 201", "Tunis", "python", "py_run", now - timedelta(days=12))
    placed("karim", "Karim Haddad", "+216 29 000 202", "Ariana", "python", "py_run", now - timedelta(days=12))
    placed("mehdi", "Mehdi Sassi", "+216 29 000 203", "Sousse", "python", "py_run", now - timedelta(days=11), mode="onsite")
    placed("yara", "Yara Khelifi", "+216 29 000 205", "Sfax", "python", "py_live", now - timedelta(days=14))
    placed("omar", "Omar Gharbi", "+216 29 000 204", "Nabeul", "python", "py_soon", now - timedelta(days=2))
    placed("hedi", "Hedi Bouzid", "+216 29 000 206", "Monastir", "devops", "dv_run", now - timedelta(days=45))
    placed("sara", "Sara Ayari", "+216 29 000 207", "Bizerte", "marketing", "mk_done", now - timedelta(days=55))
    # A second program paid for later: Karim's DevOps waits for its payment (record it: the calendar of when it starts).
    karim = people["karim"][0]
    people["karim_devops"] = (karim, _registration(db, karim, programs["devops"], paid=False, when=now - timedelta(hours=3)))
    # Registered yesterday, nothing paid: the one payment reminder is due.
    rim = _person(db, "Rim Jlassi", "rim", "+216 29 000 208", "Tunis")
    people["rim"] = (rim, _registration(db, rim, programs["python"], paid=False, when=now - timedelta(hours=25)))
    db.flush()
    for group in classes.values():
        enrollment_service.refresh_class_status(db, group, now, announce=False)
    db.flush()

    # Week 1 of the running Python class: the professor's notes, a file (not shared yet), its questions.
    run = classes["py_run"]
    db.add(ClassWeek(class_group_id=run.id, week_number=1, notes=WEEK_ONE_NOTES))
    folder = course_materials.storage_dir()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "test-copy-week1.txt").write_text(WEEK_ONE_FILE, encoding="utf-8")
    db.add(ClassMaterial(class_group_id=run.id, week_number=1, filename="semaine-1-variables.txt", stored_name="test-copy-week1.txt",
                         content_type="text/plain", size=len(WEEK_ONE_FILE.encode("utf-8")), kind="document", learned_status="read",
                         learned_text=WEEK_ONE_FILE, note="Le support de la semaine 1"))
    for question, options, correct in WEEK_ONE_QUESTIONS:
        db.add(WeekQuestion(class_group_id=run.id, week_number=1, question=question, options=json.dumps(options, ensure_ascii=False),
                            correct_answer=correct, status="ready", author="admin", source_name="Le support de la semaine 1"))
    # Mehdi missed the first session (the follow-up of who drops out).
    first = sorted(run.sessions, key=lambda item: item.session_date)[0] if run.sessions else None
    if first is not None:
        for key, status in (("lina", "present"), ("karim", "present"), ("mehdi", "absent")):
            candidate, registration = people[key]
            db.add(Attendance(class_group_id=run.id, session_id=first.id, registration_id=registration.id, candidate_id=candidate.id,
                              status=status, marked_by="Nour Ben Salah"))
    db.commit()

    base = os.getenv("PUBLIC_BASE_URL") or f"http://127.0.0.1:{sandbox.PORT}"
    sent = 0
    try:
        outcome = weekly_questions.send_week(db, run, 1, base_url=base, manual=True)
        sent += outcome.get("sent", 0) if isinstance(outcome, dict) else 0
    except Exception:
        logger.exception("Test copy: the week's questions were not sent")
    for key in ("omar",):                   # before the start of their class: the level check (it comes once paid)
        try:
            quiz = level_check.prepare(db, people[key][1])
            level_check.send(db, quiz, base, manual=True)
            sent += 1
        except Exception:
            logger.exception("Test copy: a level check was not sent")
    db.commit()
    sandbox.record("note", "", "A new sample centre was made", f"{len(people) - 1} candidates, {len(classes)} classes, 3 programs.", marker="built")
    return {"admins": admins, "candidates": len({candidate.id for candidate, _ in people.values()}), "classes": len(classes), "sent": sent}


def built(db: Session) -> bool:
    from app.models import Professor

    return db.query(Professor.id).filter(Professor.email.like("%@test-copy.local")).first() is not None
