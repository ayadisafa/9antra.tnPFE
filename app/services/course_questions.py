"""Questions about the learning itself (an exercise, a lesson, an error, a notion of the subject, "I did not
understand"), asked by email, WhatsApp or SMS.

Only a candidate who paid for the program gets an answer to those: their question goes to the professor of their
class (in the application, by email and on WhatsApp), the professor answers in the application, and the answer goes
back to the candidate by the way they wrote, or by email, WhatsApp or both, as the professor chooses. Someone who has
not paid is told, with a fixed text, that the registration must be paid first. Questions about prices, dates or what a
program covers are not these: the assistant answers them for everyone, as before.

A professor who has not answered after a day is reminded once (application, email, WhatsApp); after two days the
admin is told. The professor may write a few words: they are reworded into a full answer when asked (the figures and
links are checked).

The system learns from the professors: an answer kept for the next candidates (not one about a candidate's own work)
is given again by itself to a candidate of the same program who asks that very question, and the professor who wrote
it is told. A question that only looks like one answered before still goes to the professor, with the earlier answer
ready to send in one tap; sent as it is, that wording is answered alone next time. A professor's answer is for the
candidates of its program only (a Python answer never answers a Java question).

Every answer that went is kept (models/professor_answer.py): the admin reads each conversation, and may warn the
professor about an answer, correct it, or stop it from being given again. A professor who answers by email (replying
to the question) answers the same way, when only one question waits for them.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

REMIND_AFTER = timedelta(hours=24)
TELL_ADMIN_AFTER = timedelta(hours=48)
FOLLOW_UP_DAYS = 14         # a reply to an answer given again goes to the professor, within these days

_LEARNING = re.compile(
    r"(exercice|exercise|\btp\b|\btd\b|devoir|homework|assignment|projet|project|le cours d|la s[ée]ance d|the lesson|the session|"
    r"lesson|le chapitre|chapter|support de cours|slides|diapo|enregistrement|recording|replay|"
    r"je n['’]?ai pas compris|pas compris|didn['’]?t understand|don['’]?t understand|mafhemtch|mafhamtech|"
    r"explique|expliquer|explain|comment (on )?(fait|faire|installer|utiliser|configurer|corriger)|how (do|can) (i|we) (install|use|fix|configure|run|solve)|"
    r"erreur|error|bug|exception|ne (marche|fonctionne) pas|doesn['’]?t work|not working|install(er|ation)?\b|"
    r"\bcode\b|fonction|function|variable|requ[êe]te|query)",
    re.I,
)
# Words that make it an information question, not a learning one (a program's name alone says nothing).
_INFO = re.compile(r"(prix|price|tarif|combien|9adech|co[uû]t|payer|paiement|inscri|register|registration|date|quand|when|"
                   r"horaire|schedule|commence|start|certificat|certificate|o[uù] (se trouve|est)|adresse|address|location|"
                   r"brochure|pdf|catalogue|documentation du programme|programme d[ée]taill[ée])", re.I)
# Notions of the subjects taught: a technical question, for the professor when it comes from a candidate in a class.
# Only from them: a prospect asking whether a program covers databases is asking about the program.
_NOTION = re.compile(
    r"(diff[ée]rence entre|difference between|syntax|compil|boucle|\bloops?\b|pointeur|pointer|algorithm|h[ée]ritage|"
    r"inheritance|r[ée]cursi|recursion|librair|biblioth[eè]que|librar(y|ies)|ligne de commande|command line|terminal|"
    r"dataframe|d[ée]clarer|declare|\barray|dictionnaire|dictionary|tuple|constructeur|constructor|polymorphi|"
    r"git (push|pull|commit|clone|merge|rebase)|docker (run|build|compose)|\bnpm\b|pip install|\bimport\b|debug|d[ée]bogu|"
    r"\.(py|js|ts|java|html|css|sql|cpp|ipynb)\b)", re.I)
# Words of a question about what a program covers: the assistant's (it knows the programs), not the professor's.
_COVERS = re.compile(r"(couvre|contient|inclu|include|cover|programme|curriculum|contenu|content of|on apprend|"
                     r"we learn|vous enseignez|you teach|au programme|in the program)", re.I)
# A question about this candidate's own work: its answer is theirs, not one for the next candidates.
_OWN_WORK = re.compile(
    r"(\b(mon|ma|mes|notre|my|our)\s+(code|programme|program|script|projet|project|exercice|exercise|tp|devoir|homework|"
    r"erreur|error|fichier|file|travail|work|solution|r[ée]ponse|answer|compte|account|note|grade|pc|ordinateur|laptop)\b|"
    r"ci-joint|pi[eè]ce jointe|attached|capture d['’]?[ée]cran|screenshot|chez moi|on my)", re.I)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()


def is_learning_question(text: str) -> bool:
    """A question about the learning itself, not about prices, dates or what a program covers."""
    text = text or ""
    learning = len(_LEARNING.findall(text))
    if not learning:
        return False
    return learning >= 2 or not _INFO.search(text)


def is_technical(text: str) -> bool:
    """A question about a notion of the subject ("la différence entre une liste et un tuple ?"): the professor's, when
    the candidate follows a class (the caller checks it), never a question about prices, dates or what is covered."""
    text = text or ""
    return bool(_NOTION.search(text)) and not _INFO.search(text) and not _COVERS.search(text)


def own_work(text: str) -> bool:
    """About this candidate's own code, exercise or file: its answer is not kept for the next candidates by default."""
    return bool(_OWN_WORK.search(text or ""))


def class_of(db: Session, candidate, text: str = ""):
    """(registration, class) the question is about: the paid registration with a class, the one named first.
    (None, None) when the candidate has paid for no program with a class."""
    from app.models.classgroup import ClassStatus
    from app.models.registration import PaymentStatus, RegistrationStatus

    from app.services import monthly

    paid = _paid_with_class(candidate)
    if not paid:
        return None, None
    said = _plain(text)
    named = [item for item in paid if item.program_name and _plain(item.program_name) in said]
    running = [item for item in paid if item.class_group.status == ClassStatus.ONGOING]
    chosen = (named or running or paid)[0]
    return chosen, chosen.class_group


def _paid_with_class(candidate) -> list:
    """Paid, or in their class with a month owed but not paused yet (the days of grace, services/monthly.py)."""
    from app.models.registration import PaymentStatus, RegistrationStatus

    from app.services import monthly

    return [item for item in candidate.registrations if (item.payment_status == PaymentStatus.PAID or not monthly.paused(item))
            and item.status not in (RegistrationStatus.CANCELLED,) and item.class_group is not None and not monthly.stopped(item)]


def ongoing_class_of(db: Session, candidate, text: str = ""):
    """(registration, class) of the class RUNNING now that the question is about (the program it names, else theirs).
    (None, None) when none runs: course questions are only for the candidates of a class in progress."""
    from app.models.classgroup import ClassStatus

    paid = _paid_with_class(candidate)
    said = _plain(text)
    named = [item for item in paid if item.program_name and _plain(item.program_name) in said]
    running = [item for item in (named or paid) if item.class_group.status == ClassStatus.ONGOING]
    return (running[0], running[0].class_group) if running else (None, None)


_NOT_ONGOING = {
    "not_started": {"fr": "Votre classe {name} (« {program} ») commence le {date} : dès sa première séance, vos questions sur le cours vont à votre formateur, qui vous répond.",
                    "en": "Your class {name} (“{program}”) starts on {date}: from its first session, your questions about the course go to your professor, who answers you."},
    "ended": {"fr": "Votre classe {name} (« {program} ») est terminée : les questions sur le cours sont réservées aux candidats d'une classe en cours, à qui leur formateur répond.",
              "en": "Your class {name} (“{program}”) has ended: questions about the course are for the candidates of a class in progress, whose professor answers them."},
    "no_class": {"fr": "Vous n'êtes pas encore dans une classe de « {program} » : dès que vous y êtes placé(e) et qu'elle a commencé, vos questions sur le cours vont à votre formateur.",
                 "en": "You are not in a class of “{program}” yet: once you are placed in one and it has started, your questions about the course go to your professor."},
}


def not_ongoing(db: Session, candidate, text: str = "", language: str = "fr") -> dict | None:
    """Why a course question of this candidate is not taken: their class has not started, has ended (or their months are
    over), or they have no class yet. {"state", "text", "note"}; None when they have paid for nothing (pay first)."""
    from app.models.classgroup import ClassStatus
    from app.models.registration import PaymentStatus, RegistrationStatus
    from app.services import monthly
    from app.services.schedule_utils import class_end_dt, class_start_dt, format_date_en, format_date_fr

    lang = "en" if language == "en" else "fr"
    said = _plain(text)
    mine = [item for item in candidate.registrations if item.status != RegistrationStatus.CANCELLED]
    named = [item for item in mine if item.program_name and _plain(item.program_name) in said]
    pool = named or mine
    with_class = [item for item in pool if item.class_group is not None and (item in _paid_with_class(candidate) or monthly.stopped(item)
                                                                               or item.class_group.status == ClassStatus.COMPLETED)]
    soon = [item for item in with_class if item.class_group.status == ClassStatus.NOT_STARTED and not monthly.stopped(item)]
    if soon:
        item = soon[0]
        start = class_start_dt(item.class_group)
        date = (format_date_en(start) if lang == "en" else format_date_fr(start)) if start else ("soon" if lang == "en" else "bientôt")
        return {"state": "not_started", "text": _NOT_ONGOING["not_started"][lang].format(name=item.class_group.name, program=item.program_name or "", date=date),
                "note": f"A question about the course, but their class {item.class_group.name} has not started yet: they were told when it does."}
    if with_class:
        item = with_class[0]
        return {"state": "ended", "text": _NOT_ONGOING["ended"][lang].format(name=item.class_group.name, program=item.program_name or ""),
                "note": f"A question about the course, but their class {item.class_group.name} is over"
                        + (f" (ended {class_end_dt(item.class_group):%d/%m/%Y})" if class_end_dt(item.class_group) else "") + ": course questions are for a class in progress."}
    waiting = [item for item in pool if item.class_group is None and item.payment_status == PaymentStatus.PAID]
    if waiting:
        return {"state": "no_class", "text": _NOT_ONGOING["no_class"][lang].format(program=waiting[0].program_name or ""),
                "note": "A question about the course from a candidate not placed in a class yet: they were told it comes once their class runs."}
    return None


# What a question says, without the words every question has: a passage of the course must hold them.
_STOP = set("""le la les un une des de du d l et ou en a au aux est sont ce cet cette ces que qui quoi quel quelle quels quelles comment
pourquoi quand je tu il elle on nous vous ils elles me te se mon ma mes ton ta tes son sa ses notre votre leur leurs pas ne plus moins tres
bien avec sans pour par sur sous dans entre difference differences c qu s n y faire fait faut peut peux pouvez sais savoir veut dire
the a an of to in on at for and or is are was be it this that what how why when which who do does did can could i you we they my your
between with without from by about please merci bonjour bonsoir svp hello thanks question questions cours course formation explique
expliquer explain exemple example chose quelque aussi encore deja toujours alors donc mais car si ca cela utilise utiliser use using
fonctionne fonctionnent marche marchent sert servir signifie ecrit ecrire work works mean means compris comprend comprendre understand
arrive didn don doesn t vraiment really svp stp""".split())


def key_words(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9+#]+", _plain(text))
    return {word[:-1] if len(word) > 4 and word.endswith("s") else word for word in words
            if word not in _STOP and (len(word) >= 3 or word in ("c", "r", "go", "js", "ai", "ia"))}


def from_course(db: Session, class_group, question: str) -> dict | None:
    """The passage of their own course (the files, notes and plan of the weeks already taught in their class) that holds
    what the question asks: {"week", "name", "text"}; None when no passage holds it surely. Quoted, never rewritten."""
    from app.services import course_materials

    keys = key_words(question)
    if len(keys) < 2 or class_group is None:
        return None
    needed = max(2, -(-len(keys) * 3 // 4))
    best, best_score = None, 0
    for week in range(1, max(1, int(class_group.current_week or 1)) + 1):
        for source in course_materials.sources(db, class_group.id, week):
            sentences = [part.strip() for part in re.split(r"(?<=[.!?;])\s+|\n+", source["text"] or "") if len(part.strip()) >= 25]
            for index in range(len(sentences)):
                for size in (1, 2):
                    passage = " ".join(sentences[index:index + size])
                    if len(passage) > 420 or (size == 2 and index + 1 >= len(sentences)):
                        continue
                    score = len(keys & key_words(passage))
                    if score >= needed and (score > best_score or (score == best_score and best is not None and len(passage) < len(best["text"]))):
                        best, best_score = {"week": week, "name": source["name"], "key": source["key"], "text": passage}, score
    return best


def course_passage_text(found: dict, language: str = "fr") -> str:
    key = str(found.get("key") or "")
    if language == "en":
        where = ("your professor's notes" if key == "notes" else "the course plan" if key.startswith("plan:")
                 else "9antra.tn" if key.startswith("site:") else f"“{found['name']}”")
        return f"Meanwhile, here is what your course says about it (week {found['week']}, {where}):\n“{found['text']}”"
    where = ("les notes de votre formateur" if key == "notes" else "le plan du cours" if key.startswith("plan:")
             else "9antra.tn" if key.startswith("site:") else f"« {found['name']} »")
    return f"En attendant, voici ce que votre cours en dit (semaine {found['week']}, {where}) :\n« {found['text']} »"


def unpaid_registration(candidate, text: str = ""):
    """The unpaid registration the question is about (the one named, or the only one)."""
    from app.models.registration import RegistrationStatus

    owing = [item for item in candidate.registrations if item.status != RegistrationStatus.CANCELLED and (item.remaining_amount or 0) > 0]
    said = _plain(text)
    named = [item for item in owing if item.program_name and _plain(item.program_name) in said]
    return (named or owing or [None])[0]


def professor_of(db: Session, class_group):
    from app.models import Professor

    if class_group is None:
        return None
    if class_group.professor_id:
        return db.get(Professor, class_group.professor_id)
    if class_group.professor_name:
        return db.query(Professor).filter(Professor.name == class_group.professor_name).first()
    return None


def professor_line(db: Session, candidate, language: str = "fr") -> str:
    """"You can also ask your professor, X (email)": for a candidate whose class is running and has a professor."""
    _, class_group = ongoing_class_of(db, candidate)
    professor = professor_of(db, class_group)
    if professor is None:
        return ""
    contact = f" ({professor.email})" if professor.email else ""
    if language == "en":
        return f"You can also ask your questions to your professor, {professor.name}{contact}."
    return f"Vous pouvez aussi poser vos questions à votre formateur, {professor.name}{contact}."


def pay_first_text(registration, language: str = "fr") -> str:
    if registration is None:
        return ("To ask questions about a course's content, you first need to register and pay for it."
                if language == "en" else
                "Pour poser des questions sur le contenu d'un cours, il faut d'abord vous inscrire à la formation et la régler.")
    remaining = f"{registration.remaining_amount:g} DT"
    if language == "en":
        return (f"Questions about the content of “{registration.program_name}” are answered once the registration is paid "
                f"(remaining: {remaining}). As soon as we receive your payment, you can ask your professor directly.")
    return (f"Les questions sur le contenu de la formation « {registration.program_name} » sont traitées une fois l'inscription "
            f"réglée (reste à payer : {remaining}). Dès réception de votre paiement, vous pourrez poser vos questions à votre formateur.")


def forwarded_text(professor, language: str = "fr") -> str:
    contact = f" Vous pouvez aussi lui écrire directement : {professor.email}." if professor.email else ""
    if language == "en":
        contact = f" You can also write to them directly: {professor.email}." if professor.email else ""
        return f"Your question was sent to your professor, {professor.name}, who will answer you here soon.{contact}"
    return f"Votre question a été transmise à votre formateur, {professor.name}, qui vous répondra ici rapidement.{contact}"


# ------------------------------------------------------------------
# What the professors taught: their answers, kept for the candidates of their program
# ------------------------------------------------------------------

def question_of(message) -> str:
    from app.services import email_threads

    return (message.question or email_threads.snippet(message.body, 240) or "").strip()


def learnt_answers(db: Session, *, program_id: str | None = None, professor_id: str | None = None) -> list:
    """The answers learnt from professors that are still given (of one program, or of one professor)."""
    from app.models.knowledge import KnowledgeEntry
    from app.services.knowledge_service import PROFESSOR_ANSWER

    query = db.query(KnowledgeEntry).filter(KnowledgeEntry.source_key.like(f"{PROFESSOR_ANSWER}%"), KnowledgeEntry.is_active.is_(True))
    if program_id is not None:
        query = query.filter(KnowledgeEntry.program_id == program_id)
    if professor_id is not None:
        query = query.filter(KnowledgeEntry.source_key.like(f"{PROFESSOR_ANSWER}{professor_id}:%"))
    return query.order_by(KnowledgeEntry.updated_at.desc()).all()


def author_of(db: Session, entry):
    """The professor who wrote a learnt answer."""
    from app.models import Professor
    from app.services.knowledge_service import PROFESSOR_ANSWER

    key = (entry.source_key or "") if entry is not None else ""
    if not key.startswith(PROFESSOR_ANSWER):
        return None
    return db.get(Professor, key[len(PROFESSOR_ANSWER):].split(":")[0])


def _asked(texts) -> list[set]:
    from app.services.knowledge_service import tokenize

    return [tokens for tokens in (tokenize(text) for text in texts if text) if tokens]


def answered_before(db: Session, program_id: str | None, *texts: str):
    """The answer a professor of this program gave to this very question (one of its sure wordings, word for word once
    the small words are gone), or None. Only this one is given again by itself."""
    from app.services.knowledge_service import carries, tokenize, wordings_of

    asked = _asked(texts)
    if not program_id or not asked:
        return None
    for entry in learnt_answers(db, program_id=program_id):
        for item in wordings_of(entry):
            if item["sure"] and any(carries(tokens, tokenize(item["q"])) for tokens in asked):
                return entry
    return None


def alike(db: Session, program_id: str | None, *texts: str, most: int = 3) -> list[dict]:
    """Answers professors of this program gave to questions like this one, best first: [{"entry", "wording", "same",
    "score", "by"}]. For the professor to send in one tap; never given by themselves (only "same" ones are)."""
    from app.services import meaning
    from app.services.knowledge_service import ALIKE_QUESTION, carries, sameness, tokenize, wordings_of

    asked = _asked(texts)
    if not program_id or not asked:
        return []
    entries = learnt_answers(db, program_id=program_id)
    found: dict[str, dict] = {}
    for entry in entries:
        best, wording, same = 0.0, entry.title, False
        for item in wordings_of(entry):
            known = tokenize(item["q"])
            if item["sure"] and any(carries(tokens, known) for tokens in asked):
                best, wording, same = 1.0, item["q"], True
                break
            close = max((sameness(tokens, known) for tokens in asked), default=0.0)
            if close > best:
                best, wording = close, item["q"]
        if same or best >= ALIKE_QUESTION:
            found[entry.id] = {"entry": entry, "wording": wording, "same": same, "score": best}
    if not found and entries:
        # In other words or another language: the one closest in meaning, when it is clearly the closest.
        close = meaning.closest(next(text for text in texts if text), {entry.id: [item["q"] for item in wordings_of(entry)] for entry in entries},
                                floor=0.55, margin=0.05)
        if close is not None:
            entry = next(entry for entry in entries if entry.id == close["key"])
            found[entry.id] = {"entry": entry, "wording": close["example"], "same": False, "score": close["score"]}
    rows = sorted(found.values(), key=lambda row: (not row["same"], -row["score"]))[:most]
    for row in rows:
        author = author_of(db, row["entry"])
        row["by"] = author.name if author is not None else ""
    return rows


def learn(db: Session, *, question: str, answer: str, professor, program_id: str | None, asked_id: str | None):
    """Keep a professor's answer for the next candidates of this program who ask the same question; an answer already
    learnt for it is replaced (the latest is the one given). Returns the learnt answer."""
    import uuid

    from app.models.knowledge import KnowledgeEntry
    from app.services import knowledge_service
    from app.services.knowledge_service import PROFESSOR_ANSWER, question_key, wordings_of

    question = " ".join((question or "").split())[:300]
    answer = (answer or "").strip()
    if not question or not answer or professor is None:
        return None
    key = question_key(question)
    entry = next((item for item in (learnt_answers(db, program_id=program_id) if program_id else [])
                  if any(question_key(wording["q"]) == key for wording in wordings_of(item) if wording["sure"])), None)
    source_key = f"{PROFESSOR_ANSWER}{professor.id}:{asked_id or uuid.uuid4().hex}"
    if entry is None:
        entry = KnowledgeEntry(kind="faq", origin="learned", program_id=program_id, source_key=source_key, source_email_id=asked_id,
                               title=question, content=answer)
        db.add(entry)
        db.flush()
    else:
        entry.source_key, question = source_key, entry.title          # answered again: the latest professor's answer is given
    try:
        return knowledge_service.save_entry(db, title=question, content=answer, entry_id=entry.id, origin="learned", source_email_id=asked_id)
    except ValueError:
        return None


def answered_before_text(db: Session, entry, registration, language: str = "fr") -> str:
    """The answer a professor gave before, for a candidate who asks the same question."""
    author = author_of(db, entry)
    who = author.name if author is not None else ("a professor" if language == "en" else "un formateur")
    program = getattr(registration, "program_name", None) or ""
    if language == "en":
        of = f", professor of “{program}”," if program else ""
        return (f"Your question was asked before, and {who}{of} answered it:\n\n{entry.content}\n\n"
                "If it is not quite your question, reply to this message saying more: it will go to your professor.")
    of = f", formateur de « {program} »," if program else ""
    return (f"Votre question a déjà été posée, et {who}{of} y a répondu :\n\n{entry.content}\n\n"
            "Si ce n'est pas tout à fait votre question, répondez à ce message en la précisant : elle sera transmise à votre formateur.")


def follows_given_again(db: Session, thread) -> bool:
    """A reply to an answer given again by itself ("that's not quite it…"): it goes to the professor, as promised."""
    from app.models.professor_answer import ProfessorAnswer

    if thread is None:
        return False
    since = datetime.utcnow() - timedelta(days=FOLLOW_UP_DAYS)
    return (db.query(ProfessorAnswer.id).filter(ProfessorAnswer.thread_id == thread.id, ProfessorAnswer.how == "again",
                                                ProfessorAnswer.created_at >= since).first() is not None)


def given_again(db: Session, entry, *, candidate, message, thread, registration, class_group, ways: str) -> None:
    """An earlier answer went by itself: counted, kept for the admin to read, and its professor told (application)."""
    from app.models.professor_answer import ProfessorAnswer
    from app.services import team_messages

    entry.use_count = (entry.use_count or 0) + 1
    entry.last_used_at = datetime.utcnow()
    author = author_of(db, entry)
    db.add(ProfessorAnswer(professor_id=author.id if author is not None else None, candidate_id=candidate.id, question_email_id=message.id,
                           entry_id=entry.id, thread_id=thread.id if thread is not None else None,
                           class_name=class_group.name if class_group is not None else None,
                           program_name=getattr(registration, "program_name", None), question=(message.body or "").strip() or entry.title,
                           answer=entry.content, how="again", ways=ways, learnt=True))
    db.flush()
    if author is not None:
        from app.services.settings_service import public_base_url

        team_messages.send(db, f"professor:{author.id}",
                           f"Votre réponse à « {entry.title} » a été envoyée telle quelle à {candidate.full_name or candidate.email}"
                           + (f" ({class_group.name})" if class_group is not None else "")
                           + ", qui a posé la même question. Rien à faire ; pour la changer ou ne plus la donner seule : Mon espace › Questions et réponses.",
                           ["app"], author="The assistant", cta=("Questions et réponses", f"{public_base_url(db)}/teacher/space#answers"))


# ------------------------------------------------------------------
# The question sent to the professor, and their answer
# ------------------------------------------------------------------

def forward(db: Session, *, candidate, message, registration, class_group, professor) -> object:
    """Send the candidate's question to their professor (application, email, WhatsApp). Returns the team message."""
    from app.services import team_messages

    key = f"professor:{professor.id}"
    question = (message.body or "").strip()
    earlier = alike(db, getattr(registration, "program_id", None), question_of(message), question[:600], most=1)
    hint = ("\n\nUne réponse déjà donnée à une question proche vous attend dans l'application : un clic suffit pour la renvoyer."
            if earlier else "")
    passage = from_course(db, class_group, question_of(message) or question[:400])
    if passage is not None:
        hint += f"\n\nCe que votre cours en dit (semaine {passage['week']}, {passage['name']}) : « {passage['text']} »"
    text = (f"Question de {candidate.full_name or candidate.email} ({class_group.name}, {registration.program_name}) :\n\n"
            f"{question}\n\nRépondez dans l'application (Messages) : votre réponse lui est envoyée.{hint}")
    kept = team_messages.send(db, key, text, ["app", "email", "whatsapp"], author="The assistant",
                              subject=f"Question de {candidate.full_name or candidate.email}")
    first = kept[0] if kept else None
    if first is not None:
        first.question_message_id = message.id
        first.question_candidate_id = candidate.id
        db.flush()
    return first


def waiting_for(db: Session, professor_key: str) -> list:
    """The candidates' questions this professor has not answered yet."""
    from app.models.team_message import TeamMessage

    return (db.query(TeamMessage).filter(TeamMessage.person == professor_key, TeamMessage.question_message_id.isnot(None),
                                         TeamMessage.answered_at.is_(None))
            .order_by(TeamMessage.created_at.asc()).all())


WAYS = ("asked", "email", "whatsapp", "both")


def ways_for(candidate, thread) -> dict:
    """How the professor's answer can go: {"asked": "email" | "whatsapp" | "sms", "ways": [...]} ("asked" = the way the
    candidate wrote, first; email and WhatsApp when they can be reached so; both when both can)."""
    from app.services import whatsapp

    asked_on = getattr(thread, "channel", None) or "email"
    can_mail = bool(getattr(candidate, "email", None))
    can_whatsapp = whatsapp.normalise(getattr(candidate, "phone", None)) is not None
    ways = ["asked"]
    if asked_on != "email" and can_mail:
        ways.append("email")
    if asked_on != "whatsapp" and can_whatsapp:
        ways.append("whatsapp")
    if can_mail and can_whatsapp:
        ways.append("both")
    return {"asked": asked_on, "ways": ways}


def _deliver(db: Session, candidate, thread, ways: str, signed: str, *, quote: str, author: str, note: str, language: str, subject: str,
             files: list | None = None) -> list:
    """Send the answer the way(s) chosen. Returns [(way, message)] of what went (a WhatsApp waiting for the admin's
    phone counts: the admin sees it to send)."""
    from app.services import email_assistant, email_threads, whatsapp_inbox

    asked_on = getattr(thread, "channel", None) or "email"
    wanted = {"email": ["email"], "whatsapp": ["whatsapp"], "both": ["email", "whatsapp"]}.get(ways, [asked_on])
    if files and "email" not in wanted and getattr(candidate, "email", None):
        wanted = [*wanted, "email"]              # a file goes by email: WhatsApp and SMS carry the words only
    went = []
    for way in dict.fromkeys(wanted):
        words = signed
        if files and way != "email":
            words = f"{signed}\n\n" + ("(The attached file is sent to you by email.)" if language == "en" else "(Le fichier joint vous est envoyé par email.)")
        plain, html_body = email_assistant.compose_reply(db, candidate, words, language=language, quote=quote if way == "email" else None)
        if way == "email" and asked_on == "email":
            sent = email_threads.deliver(db, candidate, subject, plain, html_body, kind="reply", author=author, thread=thread,
                                         language=language, note=note, files=files or None)
        elif way == asked_on:
            sent = email_threads.deliver(db, candidate, subject, plain, html_body, kind="reply", author=author, thread=thread,
                                         language=language, note=note)
        elif way == "whatsapp":
            sent = whatsapp_inbox.send(db, candidate, plain, kind="reply", author=author, language=language, note=note)
        else:
            sent = email_threads.deliver(db, candidate, subject, plain, html_body, kind="reply", author=author, language=language, note=note,
                                         files=files or None)
        if sent is not None and sent.status != "failed":
            went.append((way, sent))
    return went


def answer(db: Session, question_row, text: str, *, professor_name: str, reword: bool = False, keep: bool | None = None,
           reuse_id: str | None = None, ways: str = "asked", how: str = "professor", files: list | None = None):
    """The professor's answer, sent to the candidate (the way they wrote, or by email, WhatsApp or both), reworded into
    a full answer when asked, kept for the admin to read, and learnt for the next candidates of the program who ask the
    same (`keep`; by default not when the question is about the candidate's own work). `reuse_id`: an earlier answer
    they chose to send again; sent as it is, the candidate's wording joins it (answered alone next time)."""
    from app.models import Candidate, Professor
    from app.models.candidate_email import CandidateEmail
    from app.models.email_thread import EmailThread
    from app.models.knowledge import KnowledgeEntry
    from app.models.professor_answer import ProfessorAnswer
    from app.services import email_assistant, knowledge_service
    from app.services.notification_service import create_notification

    asked = db.get(CandidateEmail, question_row.question_message_id)
    candidate = db.get(Candidate, question_row.question_candidate_id)
    if asked is None or candidate is None:
        raise ValueError("This question is not linked to a candidate any more.")
    thread = db.get(EmailThread, asked.thread_id)
    language = "en" if (asked.language or "") == "en" else "fr"
    written = text.strip()
    said = written
    earlier = db.get(KnowledgeEntry, reuse_id) if reuse_id else None
    if earlier is not None and " ".join(said.split()) != " ".join((earlier.content or "").split()):
        earlier = None                         # changed: it is their own answer now
    if reword and earlier is None:
        from app.services import reply_writer

        try:
            done = reply_writer.reformulate(said, first_name=(candidate.full_name or "").split(" ")[0], question=asked.body or "", language=language)
        except Exception:                      # the local model may be away: the professor's own words go
            done = None
        if done and done.get("reply") and not done.get("warning"):
            said = done["reply"].strip()
    if files:
        from app.services import course_requests

        _, its_class = class_of(db, candidate, asked.body or "")
        if not course_requests.allowed(its_class):
            raise ValueError("The admin has not allowed files for this class's candidates: send your answer without the file.")
    went = _deliver(db, candidate, thread, ways if ways in WAYS else "asked", f"{said}\n\n— {professor_name}", quote=asked.body,
                    author=f"professor:{professor_name}", note=f"Answered by the professor, {professor_name}"
                    + (f", with {len(files)} file(s)." if files else "."), language=language,
                    subject=f"Re: {thread.subject}" if thread else "Votre question", files=files)
    if not went:
        raise ValueError("The answer could not be delivered to the candidate. The centre was told.")
    question_row.answered_at = datetime.utcnow()
    asked.status, asked.requires_admin, asked.replied_at = "replied", False, datetime.utcnow()
    question = question_of(asked)
    professor = None
    if (question_row.person or "").startswith("professor:"):
        professor = db.get(Professor, question_row.person.split(":", 1)[1])
    registration, class_group = class_of(db, candidate, asked.body or "")
    if keep is None:
        keep = not own_work(f"{asked.subject or ''}\n{asked.body or ''}")
    # Learnt: the next time a candidate of this program asks this, every assistant answers it with this answer.
    entry = earlier
    if earlier is not None:
        earlier.use_count = (earlier.use_count or 0) + 1
        earlier.last_used_at = datetime.utcnow()
        if keep and question:
            knowledge_service.add_wording(earlier, question, sure=True)
    elif keep and question:
        entry = learn(db, question=question, answer=email_assistant.clean_answer(said) or said, professor=professor,
                      program_id=getattr(registration, "program_id", None), asked_id=asked.id)
    db.add(ProfessorAnswer(professor_id=professor.id if professor is not None else None, candidate_id=candidate.id,
                           question_email_id=asked.id, team_message_id=question_row.id, entry_id=entry.id if entry is not None else None,
                           thread_id=asked.thread_id, class_name=class_group.name if class_group is not None else None,
                           program_name=getattr(registration, "program_name", None), question=(asked.body or "").strip() or question,
                           answer=said, written=written if written != said else None, how=how,
                           ways=",".join(way for way, _ in went), learnt=bool(keep and entry is not None)))
    if thread is not None:
        thread.needs_admin = False
    create_notification(db, title=f"{professor_name} answered {candidate.full_name or candidate.email}", message=written[:300],
                        category="EMAIL_ANSWERED", action_url=f"/inbox?thread={asked.thread_id}", candidate_id=candidate.id)
    db.commit()
    return went[0][1]


_QUOTED = re.compile(r"^(>|On .{4,80} wrote:|Le .{4,80} a écrit\s?:|-----Original Message|De\s?:|From:)", re.I | re.M)


def answer_by_email(db: Session, professor_key: str, text: str, professor_name: str):
    """A professor's email that replies to the question the centre sent them (the question is quoted below), when only
    one question waits for them: it is their answer (reworded, sent, learnt). Any other email (a word to the centre,
    "I'll look tomorrow") stays in their conversation with the centre. Returns the delivered answer, or None."""
    if not professor_key.startswith("professor:"):
        return None
    waiting = waiting_for(db, professor_key)
    if len(waiting) != 1:
        return None
    found = _QUOTED.search(text or "")
    if found is None or not re.search(r"Question (?:de|from)\b", text[found.start():], re.I):
        return None
    own = text[: found.start()].strip()
    if len(own) < 3:
        return None
    try:
        return answer(db, waiting[0], own, professor_name=professor_name, reword=True, how="email")
    except ValueError:
        db.rollback()
        return None


def help_for(db: Session, rows: list) -> dict:
    """For each question waiting for a professor: who asks, from which class, the earlier answers to send in one tap,
    whether it is about their own work, and the ways the answer can go. {row id: {...}}"""
    from app.models import Candidate
    from app.models.candidate_email import CandidateEmail
    from app.models.email_thread import EmailThread

    found = {}
    for row in rows:
        asked = db.get(CandidateEmail, row.question_message_id)
        candidate = db.get(Candidate, row.question_candidate_id)
        if asked is None or candidate is None:
            continue
        registration, class_group = class_of(db, candidate, asked.body or "")
        from app.services import course_requests

        found[row.id] = {"candidate": candidate, "class": class_group, "program": getattr(registration, "program_name", None),
                         "files_ok": course_requests.allowed(class_group),
                         "alike": alike(db, getattr(registration, "program_id", None), question_of(asked), (asked.body or "")[:600]),
                         "own_work": own_work(f"{asked.subject or ''}\n{asked.body or ''}"),
                         **ways_for(candidate, db.get(EmailThread, asked.thread_id))}
    return found


# ------------------------------------------------------------------
# What the admin sees and does: every conversation, a word to the professor
# ------------------------------------------------------------------

def conversations(db: Session, *, professor_id: str | None = None, most: int = 60) -> dict:
    """The candidates' questions and the professors' answers, the latest first: {"waiting": [...], "answered": [...]}."""
    from app.models import Candidate, Professor
    from app.models.candidate_email import CandidateEmail
    from app.models.knowledge import KnowledgeEntry
    from app.models.professor_answer import ProfessorAnswer
    from app.models.team_message import TeamMessage

    people = {}

    def named(model, key):
        if not key:
            return None
        if (model, key) not in people:
            people[(model, key)] = db.get(model, key)
        return people[(model, key)]

    waiting_query = db.query(TeamMessage).filter(TeamMessage.question_message_id.isnot(None), TeamMessage.answered_at.is_(None))
    answered_query = db.query(ProfessorAnswer)
    if professor_id is not None:
        waiting_query = waiting_query.filter(TeamMessage.person == f"professor:{professor_id}")
        answered_query = answered_query.filter(ProfessorAnswer.professor_id == professor_id)
    waiting = []
    seen = set()
    for row in waiting_query.order_by(TeamMessage.created_at.asc()).all():
        if row.question_message_id in seen:          # one question sent several ways: shown once
            continue
        seen.add(row.question_message_id)
        asked = db.get(CandidateEmail, row.question_message_id)
        waiting.append({"row": row, "candidate": named(Candidate, row.question_candidate_id), "question": (asked.body if asked else row.body) or "",
                        "thread_id": asked.thread_id if asked else None,
                        "professor": named(Professor, row.person.split(":", 1)[1]) if row.person.startswith("professor:") else None,
                        "hours": round((datetime.utcnow() - row.created_at).total_seconds() / 3600) if row.created_at else None})
    from app.services.schedule_utils import utc_to_local

    answered = []
    for row in answered_query.order_by(ProfessorAnswer.created_at.desc()).limit(most).all():
        entry = named(KnowledgeEntry, row.entry_id)
        answered.append({"row": row, "candidate": named(Candidate, row.candidate_id), "professor": named(Professor, row.professor_id),
                         "entry": entry, "given": (entry.use_count or 0) if entry is not None else 0,
                         "still": bool(entry is not None and entry.is_active and row.learnt),
                         "when": utc_to_local(row.created_at) if row.created_at else None,
                         "warned": utc_to_local(row.warned_at) if row.warned_at else None})
    return {"waiting": waiting, "answered": answered,
            "warned": sum(1 for item in answered if item["row"].warned_at), "again": sum(1 for item in answered if item["row"].how == "again")}


def warn(db: Session, row, text: str, *, by: str, stop: bool = False) -> None:
    """The admin's word to the professor about one answer (application, email, WhatsApp), kept on the answer; `stop`:
    the answer is not given again by itself."""
    from app.models import Candidate, Professor
    from app.models.knowledge import KnowledgeEntry
    from app.services import team_messages
    from app.services.settings_service import public_base_url

    text = (text or "").strip()
    if not text:
        raise ValueError("Write what you want to tell them first.")
    professor = db.get(Professor, row.professor_id) if row.professor_id else None
    if professor is None:
        raise ValueError("This answer has no professor any more.")
    candidate = db.get(Candidate, row.candidate_id) if row.candidate_id else None
    sent = team_messages.send(db, f"professor:{professor.id}", text, ["app", "email", "whatsapp"], author=by,
                              subject="Un mot sur votre réponse à un candidat",
                              rows=[("Candidat", (candidate.full_name or candidate.email) if candidate else "—"),
                                    ("Question", " ".join(row.question.split())[:220]), ("Votre réponse", " ".join(row.answer.split())[:300])],
                              cta=("Voir la réponse", f"{public_base_url(db)}/teacher/space#answers"))
    if not sent:
        raise ValueError("They could not be reached: add their email or phone on the Professors page.")
    row.warning, row.warned_at, row.warned_by = text, datetime.utcnow(), by
    entry = db.get(KnowledgeEntry, row.entry_id) if row.entry_id and stop else None
    if entry is not None:
        entry.is_active = False
    db.commit()


def change_learnt(db: Session, row, *, action: str, question: str = "", answer_text: str = "") -> str:
    """What the professor (or the admin) does with what was learnt from an answer: "save" a corrected question and
    answer, "stop" giving it by itself, give it "again", or "keep" an answer that was not kept. Returns what was done."""
    from app.models import Candidate, Professor
    from app.models.knowledge import KnowledgeEntry
    from app.services import knowledge_service

    entry = db.get(KnowledgeEntry, row.entry_id) if row.entry_id else None
    if action == "keep":
        if entry is not None and entry.is_active and row.learnt:
            return "kept"
        candidate = db.get(Candidate, row.candidate_id) if row.candidate_id else None
        registration, _ = class_of(db, candidate, row.question) if candidate is not None else (None, None)
        entry = learn(db, question=question or row.question, answer=answer_text or row.answer,
                      professor=db.get(Professor, row.professor_id) if row.professor_id else None,
                      program_id=getattr(registration, "program_id", None), asked_id=row.question_email_id)
        if entry is None:
            raise ValueError("It could not be kept: the question or the answer is empty.")
        entry.is_active = True
        row.entry_id, row.learnt = entry.id, True
    elif entry is None:
        raise ValueError("Nothing was learnt from this answer.")
    elif action == "save":
        knowledge_service.save_entry(db, title=question or entry.title, content=answer_text or entry.content, entry_id=entry.id)
        entry.is_active, row.learnt = True, True
    elif action == "stop":
        entry.is_active = False
    elif action == "again":
        entry.is_active, row.learnt = True, True
    else:
        raise ValueError("Unknown action.")
    db.commit()
    return action


def send_on(db: Session, message, *, by: str):
    """The admin sends a candidate's message waiting for them to the candidate's professor (the inbox): the professor
    answers it like any other question, the candidate is told. Returns the professor."""
    from app.models import Candidate
    from app.models.email_thread import EmailThread
    from app.services import email_assistant, email_threads, reply_rules

    candidate = db.get(Candidate, message.candidate_id) if message.candidate_id else None
    if candidate is None:
        raise ValueError("This message is not from a candidate.")
    registration, class_group = class_of(db, candidate, message.body or "")
    professor = professor_of(db, class_group)
    if professor is None:
        raise ValueError("They follow no class with a professor yet.")
    if forward(db, candidate=candidate, message=message, registration=registration, class_group=class_group, professor=professor) is None:
        raise ValueError("The professor could not be reached: add their email or phone on the Professors page.")
    thread = db.get(EmailThread, message.thread_id)
    message.status, message.requires_admin = "no_reply", False
    message.analysis = f"Sent to the professor, {professor.name}, by {by}; the answer goes back to {candidate.full_name or candidate.email}."
    reply_rules.mark(message, "professor", who=professor.name)
    language = "en" if (message.language or "") == "en" else "fr"
    told = f"{email_assistant.greeting_for(candidate, language)}\n\n{forwarded_text(professor, language)}"
    plain, html_body = email_assistant.compose_reply(db, candidate, told, language=language)
    email_threads.deliver(db, candidate, f"Re: {thread.subject}" if thread else "Votre question", plain, html_body, kind="reply",
                          author="system", thread=thread, language=language, note=f"Question sent to the professor, {professor.name}.")
    if thread is not None:
        thread.status, thread.needs_admin, thread.last_status = "received", False, "no_reply"
    db.commit()
    return professor


def remind_due(db: Session, now: datetime | None = None) -> int:
    """Once per question: the professor after a day (application, email, WhatsApp), the admin after two."""
    from app.models.team_message import TeamMessage
    from app.services import team_messages
    from app.services.notification_service import create_notification

    now = now or datetime.utcnow()
    done = 0
    rows = (db.query(TeamMessage).filter(TeamMessage.question_message_id.isnot(None), TeamMessage.answered_at.is_(None))
            .order_by(TeamMessage.created_at.asc()).limit(50).all())
    from app.services import timings

    remind_after, tell_after = timings.get(db, "question_remind").delta, timings.get(db, "question_admin").delta
    for row in rows:
        if row.reminded_at is None and row.created_at <= now - remind_after:
            row.reminded_at = now
            db.commit()
            team_messages.send(db, row.person, "Rappel : une question d'un candidat attend votre réponse dans l'application (Messages).",
                               ["app", "email", "whatsapp"], author="The assistant", subject="Rappel : une question attend votre réponse")
            done += 1
        elif row.reminded_at is not None and row.admin_told_at is None and row.created_at <= now - tell_after:
            row.admin_told_at = now
            found = team_messages.person(db, row.person)
            create_notification(db, title=f"{found['name'] if found else 'A professor'} has not answered a candidate for two days",
                                message=(row.body or "")[:300], category="TEAM_MESSAGE", action_url=f"/inbox/team?person={row.person}")
            done += 1
    return done
