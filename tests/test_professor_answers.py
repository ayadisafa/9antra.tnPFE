"""Professors answer the candidates' technical questions, and the system learns from them: a notion of the subject from
a candidate in a class goes to their professor (a prospect's question about a program does not); the professor sees
who asks, earlier answers to send in one tap, keeps the answer for the next candidates or not, and chooses how it goes
(the way they asked, email, WhatsApp, both); the same question from the same program is then answered by itself with
that answer (the professor is told), never for another program; a reply to it goes to the professor; the admin reads
every conversation, warns the professor, stops or corrects an answer; the inbox sends a waiting message to the
professor. Runs on a COPY; email and WhatsApp are fakes, nothing leaves this machine."""
from datetime import datetime, time as dtime, timedelta
from urllib.parse import unquote_plus

import testenv

testenv.prepare("professor_answers")
check = testenv.Checks()

import app.main as main

main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import Candidate, ClassGroup, ClassStatus, Professor, Program, Registration, User, UserSession
from app.models.candidate_email import CandidateEmail
from app.models.email_thread import EmailThread
from app.models.knowledge import KnowledgeEntry
from app.models.professor_answer import ProfessorAnswer
from app.models.registration import PaymentStatus, RegistrationStatus
from app.models.team_message import TeamMessage
from app.services import auth, course_questions, email_assistant as ea, email_threads as et, knowledge_service, reply_writer

emails = []
et._attempt = lambda recipient, subject, *rest, **kw: (emails.append((recipient, subject, rest[0] if rest else "")) or (None, False))
et.smtp_configured = lambda: True
ea.model_available = lambda: False
reply_writer.reformulate = lambda *args, **kwargs: None       # the local model is away: the professor's own words go


def where(response):
    return unquote_plus(response.headers.get("location", ""))


def to(address):
    return [text for recipient, _, text in emails if recipient == address]


db = SessionLocal()
db.query(UserSession).delete()
db.query(User).delete()
db.query(ProfessorAnswer).delete()
db.commit()
auth._admin_exists = False
auth.create_user(db, email="admin@test.local", name="Safa Admin", password="prof-answers-1", role=auth.ADMIN)
admin = TestClient(main.app, follow_redirects=False)
admin.post("/login", data={"email": "admin@test.local", "password": "prof-answers-1"})

# ---- A. What a technical question is ----
check("a notion of the subject is a technical question", course_questions.is_technical("Quelle est la différence entre une liste et un tuple ?")
      and course_questions.is_technical("Pourquoi git rebase change mes commits ?") and course_questions.is_technical("c'est quoi la récursivité ?"))
check("…not a question about what a program covers, a price or a date", not course_questions.is_technical("Est-ce que la formation couvre les bases de données et les boucles ?")
      and not course_questions.is_technical("Combien coûte la formation sur les algorithmes ?") and not course_questions.is_technical("Quand commence le module syntaxe ?"))
check("a question about the candidate's own work is told apart", course_questions.own_work("J'ai une erreur dans mon code, la boucle ne s'arrête pas")
      and course_questions.own_work("Voici une capture d'écran de mon exercice") and not course_questions.own_work("Quelle est la différence entre une liste et un tuple ?"))

# ---- B. Two programs, their classes and professors, paid candidates ----
first, second = db.query(Program).order_by(Program.name).limit(2).all()
nour = Professor(name="Nour Answers", specialties=first.name, email="nour.answers@example.com", phone="22 444 666")
sami = Professor(name="Sami Other", specialties=second.name, email="sami.other@example.com", phone="22 444 777")
db.add_all([nour, sami])
db.flush()


def class_for(name, program, professor):
    group = ClassGroup(name=name, program_id=program.id, professor_id=professor.id, professor_name=professor.name, status=ClassStatus.ONGOING,
                       start_date=datetime.now() - timedelta(days=10), total_weeks=8, start_time=dtime(9, 0), end_time=dtime(13, 0), days_of_week="sat")
    db.add(group)
    db.flush()
    return group


group_one, group_two = class_for("PA-ONE", first, nour), class_for("PA-TWO", second, sami)
auth.create_user(db, email="nour.login@example.com", name="Nour Answers", password="nour-answers-1", role=auth.PROFESSOR, professor_id=nour.id)
auth.create_user(db, email="sami.login@example.com", name="Sami Other", password="sami-other-12", role=auth.PROFESSOR, professor_id=sami.id)
prof = TestClient(main.app, follow_redirects=False)
prof.post("/login", data={"email": "nour.login@example.com", "password": "nour-answers-1"})
other_prof = TestClient(main.app, follow_redirects=False)
other_prof.post("/login", data={"email": "sami.login@example.com", "password": "sami-other-12"})


def person(name, email, program, group, phone=None, paid=True):
    one = Candidate(full_name=name, email=email, phone=phone)
    db.add(one)
    db.flush()
    db.add(Registration(candidate_id=one.id, program_id=program.id, program_name=program.name, total_amount=390, total_price=390,
                        paid_amount=390 if paid else 0, payment_status=PaymentStatus.PAID if paid else PaymentStatus.UNPAID,
                        status=RegistrationStatus.ASSIGNED if paid else RegistrationStatus.PENDING, class_group_id=group.id if paid else None))
    db.commit()
    return one


lina = person("Lina Learner", "lina.learner@example.com", first, group_one, phone="98 111 444")
rami = person("Rami Second", "rami.second@example.com", first, group_one)
yara = person("Yara Elsewhere", "yara.elsewhere@example.com", second, group_two)
dina = person("Dina Prospect", "dina.prospect@example.com", first, group_one, paid=False)
QUESTION = "Quelle est la différence entre une liste et un tuple ?"


def ask(candidate, body, key, subject="Question", in_reply_to=None):
    ea.ingest_inbound(db, sender=candidate.email, subject=subject, body=body, message_id=key, in_reply_to=in_reply_to)
    db.expire_all()
    return db.query(CandidateEmail).filter(CandidateEmail.message_id == key).one()


def waiting(candidate):
    return db.query(TeamMessage).filter(TeamMessage.question_candidate_id == candidate.id, TeamMessage.answered_at.is_(None)).all()


# ---- C. A technical question from a candidate in a class goes to their professor ----
emails.clear()
asked = ask(lina, QUESTION, "<pa-1@example.com>")
rows = waiting(lina)
check("a technical question of a candidate in a class goes to their professor", len(rows) == 1 and rows[0].person == f"professor:{nour.id}", asked.analysis)
check("…the candidate is told it went to them", any("transmise à votre formateur, Nour Answers" in text for text in to(lina.email)))
prospect = ask(dina, "Est-ce que la formation couvre les bases de données ?", "<pa-0@example.com>")
check("a prospect asking what a program covers is not sent to a professor (nor told to pay first)", not waiting(dina)
      and not any("une fois l'inscription réglée" in text for text in to(dina.email)), prospect.analysis)

# ---- D. The professor's answer box: who asks, keep it, which way ----
page = prof.get("/account/messages").text
form = page[page.index(f'id="q-{rows[0].id}"'):]
form = form[:form.index("</form>")]
check("the answer box says who asks and from which class", "Lina Learner" in form and "PA-ONE" in form, form[:300])
check("…keeps the answer for the next candidates by default", 'name="keep" value="1" checked' in form)
check("…and offers the ways: as they asked, WhatsApp, both", 'value="asked"' in form and 'value="whatsapp"' in form and 'value="both"' in form)
check("…and says the centre sees the answers", "The centre sees your answers to candidates." in form)

# ---- E. The professor answers by email and on WhatsApp; it is learnt for the program ----
emails.clear()
ANSWER = "Une liste se modifie (on ajoute, on retire), un tuple ne change plus une fois créé : il est plus rapide et sert de clé."
response = prof.post(f"/account/messages/question/{rows[0].id}/answer", data={"body": ANSWER, "keep_shown": "1", "keep": "1", "ways": "both"})
db.expire_all()
logged = db.query(ProfessorAnswer).filter(ProfessorAnswer.candidate_id == lina.id).one_or_none()
check("the answer goes by email…", "sent to the candidate" in where(response) and any(ANSWER in text and "Nour Answers" in text for text in to(lina.email)), where(response))
check("…and on WhatsApp", db.query(CandidateEmail).filter(CandidateEmail.candidate_id == lina.id, CandidateEmail.channel == "whatsapp",
                                                            CandidateEmail.direction == "outbound").count() == 1)
check("the conversation is kept for the admin, with the ways it went", logged is not None and logged.ways == "email,whatsapp" and logged.learnt
      and logged.professor_id == nour.id and logged.how == "professor")
entry = db.get(KnowledgeEntry, logged.entry_id) if logged else None
check("learnt for the program, as the professor's", entry is not None and entry.program_id == first.id
      and entry.source_key.startswith(f"{knowledge_service.PROFESSOR_ANSWER}{nour.id}:") and entry.content == ANSWER)

# ---- F. The same question in the same program: answered by itself, the professor told ----
emails.clear()
before = db.query(TeamMessage).filter(TeamMessage.person == f"professor:{nour.id}", TeamMessage.direction == "out").count()
again = ask(rami, QUESTION, "<pa-2@example.com>")
check("the same question, same program: the professor's answer goes by itself", again.status == "replied" and not waiting(rami)
      and any("a déjà été posée" in text and "Nour Answers" in text and ANSWER in text for text in to(rami.email)), (again.status, again.analysis))
told = db.query(TeamMessage).filter(TeamMessage.person == f"professor:{nour.id}", TeamMessage.direction == "out").order_by(TeamMessage.created_at.desc()).first()
check("…the professor is told it was given again", told is not None and "envoyée telle quelle à Rami Second" in told.body
      and db.query(TeamMessage).filter(TeamMessage.person == f"professor:{nour.id}", TeamMessage.direction == "out").count() == before + 1)
db.expire_all()
check("…counted, and kept for the admin", db.get(KnowledgeEntry, entry.id).use_count == 1
      and db.query(ProfessorAnswer).filter(ProfessorAnswer.candidate_id == rami.id, ProfessorAnswer.how == "again").count() == 1)

# ---- G. Never for another program ----
other = ask(yara, QUESTION, "<pa-3@example.com>")
check("the same question from another program goes to that program's professor", len(waiting(yara)) == 1
      and waiting(yara)[0].person == f"professor:{sami.id}" and not any(ANSWER in text for text in to(yara.email)), other.analysis)
ids = lambda programs: {hit["id"] for hit in knowledge_service.search(db, QUESTION, questions=[QUESTION], program_ids=programs, limit=10)}
check("the search gives a professor's answer to its program's candidates only", entry.id in ids([first.id]) and entry.id not in ids([second.id])
      and entry.id not in ids([]) and entry.id in ids(None))
check("the search by meaning keeps the same rule", (ea.taught_by_meaning(db, QUESTION, {second.id}) or {}).get("id") != entry.id)

# ---- H. A reply to the answer given again goes to the professor, as promised ----
thread = db.get(EmailThread, again.thread_id)
reply = ask(rami, "Merci, mais je voulais dire autre chose : pourquoi on ne peut pas les modifier ?", "<pa-4@example.com>",
            subject=f"Re: {thread.subject}", in_reply_to=again.message_id)
check("a reply to an answer given again goes to the professor", len(waiting(rami)) == 1 and waiting(rami)[0].person == f"professor:{nour.id}", reply.analysis)

# ---- I. A question like it: the earlier answer in one tap; sent as it is, that wording joins it ----
LIKE = "Quelle différence entre une liste, un tuple et un dictionnaire ?"
like = ask(lina, LIKE, "<pa-5@example.com>")
row = next(item for item in waiting(lina))
page = prof.get("/account/messages").text
form = page[page.index(f'id="q-{row.id}"'):]
form = form[:form.index("</form>")]
check("a question like one answered before goes to the professor, the earlier answer offered", like.status != "replied"
      and f'data-reuse="{entry.id}"' in form and "A question like it" in form, form[:500])
prof.post(f"/account/messages/question/{row.id}/answer", data={"body": ANSWER, "reuse": entry.id, "keep_shown": "1", "keep": "1"})
db.expire_all()
learnt = db.get(KnowledgeEntry, entry.id)
check("sent as it is: no second answer is kept, the wording joins the first", LIKE in learnt.confirmed_wordings
      and db.query(KnowledgeEntry).filter(KnowledgeEntry.source_key.like(f"{knowledge_service.PROFESSOR_ANSWER}%")).count() == 1, learnt.get_variants())
check("…and is given by itself next time", course_questions.answered_before(db, first.id, LIKE) is not None)

# ---- J. About their own work: not kept by default ----
mine = ask(lina, "J'ai une erreur dans mon code, la boucle ne s'arrête pas, pouvez-vous regarder ?", "<pa-6@example.com>")
row = waiting(lina)[0]
page = prof.get("/account/messages").text
form = page[page.index(f'id="q-{row.id}"'):]
form = form[:form.index("</form>")]
check("a question about their own work: “keep it” is left unticked", 'name="keep" value="1" checked' not in form and 'name="keep" value="1"' in form)
count = db.query(KnowledgeEntry).count()
prof.post(f"/account/messages/question/{row.id}/answer", data={"body": "Ta condition while utilise i mais tu augmentes j.", "keep_shown": "1"})
db.expire_all()
own = db.query(ProfessorAnswer).filter(ProfessorAnswer.question_email_id == mine.id).one()
check("…answered, kept for the admin, not learnt", not own.learnt and own.entry_id is None and db.query(KnowledgeEntry).count() == count)

# ---- K. The admin reads every conversation and warns the professor ----
page = admin.get("/professors").text
check("Professors › Questions & answers: every conversation, with the professor", 'data-tab-panel="answers"' in page and "Nour Answers" in page
      and "Given again by itself" in page and "Ta condition while" in page and "Rami Second" in page)
page = admin.get(f"/professors/{nour.id}").text
check("a professor's space: their conversations, with a way to warn them", 'id="answers"' in page and f"/professors/answers/{logged.id}/warn" in page)
emails.clear()
response = admin.post(f"/professors/answers/{logged.id}/warn", data={"text": "Ajoutez un exemple de code la prochaine fois.", "stop": "1",
                                                                      "back": f"/professors/{nour.id}#answer-{logged.id}"})
db.expire_all()
logged = db.get(ProfessorAnswer, logged.id)
check("the warning goes to the professor (email too), with the question and their answer", "Sent" in where(response)
      and any(recipient == nour.email and "Ajoutez un exemple" in text and "Votre réponse" in text for recipient, _, text in emails)
      and db.query(TeamMessage).filter(TeamMessage.person == f"professor:{nour.id}", TeamMessage.body.like("Ajoutez un exemple%"), TeamMessage.channel == "app").count() == 1,
      where(response))
check("…kept on the answer, which is no longer given by itself", logged.warning.startswith("Ajoutez") and logged.warned_by == "Safa Admin"
      and not db.get(KnowledgeEntry, entry.id).is_active)
fourth = person("Mehdi Third", "mehdi.third@example.com", first, group_one)
stopped = ask(fourth, QUESTION, "<pa-7@example.com>")
check("…the next candidate who asks goes to the professor again", stopped.status != "replied" and len(waiting(fourth)) == 1)

# ---- L. The professor's own space: the word of the admin, and what they change ----
page = prof.get("/teacher/space").text
check("their space shows their questions and answers, and the admin's word", 'id="answers"' in page and "Ajoutez un exemple de code" in page
      and "No longer given by itself" in page)
response = prof.post(f"/teacher/answers/{logged.id}", data={"action": "again"})
db.expire_all()
check("they give it by itself again", "again" in where(response) and db.get(KnowledgeEntry, entry.id).is_active, where(response))
prof.post(f"/teacher/answers/{logged.id}", data={"action": "save", "question": QUESTION, "answer": ANSWER + " Exemple : (1, 2)."})
db.expire_all()
check("they correct it: the next candidates get the new words", db.get(KnowledgeEntry, entry.id).content.endswith("Exemple : (1, 2)."))
check("another professor cannot change it", other_prof.post(f"/teacher/answers/{logged.id}", data={"action": "stop"}).status_code == 404
      and db.get(KnowledgeEntry, entry.id).is_active)
response = prof.post(f"/teacher/answers/{own.id}", data={"action": "keep"})
db.expire_all()
check("an answer not kept can be kept later", db.get(ProfessorAnswer, own.id).learnt and db.get(ProfessorAnswer, own.id).entry_id, where(response))

# ---- M. The inbox: a professor's answer is theirs; a waiting message goes to the professor in one tap ----
page = admin.get(f"/inbox?thread={asked.thread_id}").text
check("in the inbox a professor's answer shows as theirs, with a way to warn them", "· professor" in page and f"/professors/{nour.id}#answers" in page)
lost = EmailThread(candidate_id=lina.id, subject="Une question", status="needs_admin", needs_admin=True, inbound_count=1)
db.add(lost)
db.flush()
left = CandidateEmail(candidate_id=lina.id, thread_id=lost.id, direction="inbound", sender=lina.email, recipient="centre@test.local", subject="Une question",
                      body="Je n'arrive pas à faire tourner le notebook sur mon ordinateur.", status="needs_admin", requires_admin=True,
                      received_at=datetime.utcnow(), message_id="<pa-8@example.com>")
db.add(left)
db.commit()
page = admin.get(f"/inbox?thread={lost.id}").text
check("a message waiting for the admin: “Ask their professor”", f"/inbox/message/{left.id}/to-professor" in page and "Ask their professor" in page)
emails.clear()
response = admin.post(f"/inbox/message/{left.id}/to-professor")
db.expire_all()
check("…it goes to the professor, the candidate is told, nothing waits for the admin", "Sent to Nour Answers" in where(response)
      and db.query(TeamMessage).filter(TeamMessage.question_message_id == left.id, TeamMessage.person == f"professor:{nour.id}").count() == 1
      and any("transmise à votre formateur" in text for text in to(lina.email)) and db.get(CandidateEmail, left.id).status == "no_reply", where(response))

# ---- N. The knowledge page, tidying, answers by email, translations ----
page = admin.get("/inbox/knowledge").text
check("the knowledge page says the answer is a professor's, for its program only", "From a professor's answer" in page and "only for" in page)
twin = course_questions.learn(db, question=QUESTION, answer="Autre programme : un tuple est immuable.", professor=sami, program_id=second.id, asked_id=other.id)
db.commit()
knowledge_service.tidy_taught(db)
check("the same question learnt in two programs stays two answers", db.get(KnowledgeEntry, entry.id) is not None and twin is not None
      and db.get(KnowledgeEntry, twin.id) is not None)
row = waiting(yara)[0]
mail = course_questions.answer_by_email(db, f"professor:{sami.id}", "Un tuple ne se modifie pas.\n\nLe 21/11 a écrit :\n> Question de Yara Elsewhere", "Sami Other")
db.expire_all()
check("a professor's email answer is kept for the admin too", mail is not None
      and db.query(ProfessorAnswer).filter(ProfessorAnswer.candidate_id == yara.id, ProfessorAnswer.how == "email").count() == 1)
from app.services.translation_seed import MORE

check("in French and Arabic, by hand", tuple(MORE["Questions & answers"]) == ("Questions et réponses", "أسئلة وأجوبة") and "Ask their professor" in MORE
      and "Keep it for the next candidates: the same question from your program is answered by itself" in MORE)

check.done()
