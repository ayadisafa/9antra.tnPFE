"""The team chat: the admin writes to the professors and the team members (in the application, by email, WhatsApp
or SMS) and reads their answers (/inbox/team); each of them has their own page to read and answer (/account/messages).
See services/team_messages.py."""
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import auth, knowledge_service, team_messages
from app.services.schedule_utils import utc_to_local
from app.services.settings_service import get_settings
from app.template_context import notification_context

router = APIRouter(tags=["Team chat"])
templates = Jinja2Templates(directory="app/templates", context_processors=[notification_context])
templates.env.filters["local"] = lambda value: utc_to_local(value) if value else None


def _back(path: str, **params) -> RedirectResponse:
    query = urlencode({key: value for key, value in params.items() if value})
    path, _, anchor = path.partition("#")          # the notice goes before the place on the page
    return RedirectResponse(path + ("?" + query if query else "") + (f"#{anchor}" if anchor else ""), status_code=303)


def _me(request: Request):
    user = auth.current(request)
    if user is None or not user.id:
        raise HTTPException(status_code=401, detail="Sign in first.")
    return user


# ------------------------------------------------------------------
# The admin's side
# ------------------------------------------------------------------

@router.get("/inbox/team", response_class=HTMLResponse)
def team_page(request: Request, person: str = "", db: Session = Depends(get_db)):
    me = auth.current(request)
    everyone = team_messages.people(db, me_id=me.id if me else None)
    chosen = team_messages.person(db, person) if person else None
    if chosen is None and everyone and "person" not in request.query_params and request.headers.get("sec-ch-ua-mobile") != "?1":
        chosen = team_messages.person(db, everyone[0]["key"])       # on a computer, the first conversation is open
    messages = []
    if chosen is not None:
        team_messages.mark_read(db, chosen["key"])
        messages = team_messages.conversation(db, chosen["key"])
    last_in = next((bubble for bubble in reversed(messages) if bubble["direction"] == "in"), None)
    # An absence read in a professor's message: what was read and who could replace them, decided from here.
    from app.models.professor_absence import ProfessorAbsence
    from app.services import absences

    absence_views = {}
    for bubble in messages:
        found = db.get(ProfessorAbsence, bubble["absence_id"]) if bubble.get("absence_id") else None
        if found is not None and found.id not in absence_views:
            absence_views[found.id] = absences._view(db, found, with_check=absences.state(found) in absences.WAITING)
    return templates.TemplateResponse(request, "inbox_team.html", {
        "active_page": "inbox", "people": everyone, "chosen": chosen, "messages": messages, "last_in": last_in,
        "absence_views": absence_views,
        "absence_states": {"requested": "Waits for you", "insists": "Still cannot come", "accepted": "Accepted", "refused": "Refused",
                           "cancelled": "Taken back"},
        "channel_names": team_messages.CHANNEL_NAMES, "auto_reply": team_messages.answers_alone(db),
        "whatsapp_ready": __import__("app.services.whatsapp", fromlist=["configured"]).configured(),
        "waiting_phone": team_messages.waiting_phone(db),
        "notice": request.query_params.get("notice"), "error": request.query_params.get("error"),
    })


@router.post("/inbox/team/send")
def team_send(request: Request, person: str = Form(...), body: str = Form(""), channels: list[str] = Form(default=[]),
              question: str = Form(""), learn: bool = Form(False), db: Session = Depends(get_db)):
    me = _me(request)
    if not body.strip():
        return _back("/inbox/team", person=person, error="Write your message first.")
    kept = team_messages.send(db, person, body, channels, author=me.name)
    if not kept:
        return _back("/inbox/team", person=person, error="This person cannot be reached: add their email or phone number.")
    notice = []
    sent = [row for row in kept if row.status == "sent"]
    waiting = [row for row in kept if row.status == "to_send"]
    failed = [row for row in kept if row.status == "failed"]
    if sent:
        notice.append("Sent: " + ", ".join(team_messages.CHANNEL_NAMES[row.channel] for row in sent) + ".")
    if waiting:
        notice.append("Press “Open” on " + " and ".join(team_messages.CHANNEL_NAMES[row.channel] for row in waiting)
                      + " to send it from your phone.")
    if learn and question.strip():
        try:
            knowledge_service.save_entry(db, title=question.strip()[:300], content=body.strip())
            db.commit()
            notice.append("The assistant learned this answer.")
        except ValueError:
            db.rollback()
    error = "; ".join(f"{team_messages.CHANNEL_NAMES[row.channel]}: {row.error}" for row in failed) or None
    return _back("/inbox/team", person=person, notice=" ".join(notice) or None, error=error)


@router.post("/inbox/team/message/{message_id}/sent")
def team_sent(message_id: str, remove: str = Form(""), person: str = Form(""), db: Session = Depends(get_db)):
    done = team_messages.mark_sent(db, message_id, cancelled=bool(remove))
    if done is None:
        return _back("/inbox/team", person=person, error="This message was already marked.")
    return _back("/inbox/team", person=person, notice="Removed." if remove else "Marked as sent.")


@router.post("/inbox/team/contact")
def team_contact(person: str = Form(...), email: str = Form(""), phone: str = Form(""), db: Session = Depends(get_db)):
    problem = team_messages.save_contact(db, person, email=email, phone=phone)
    return _back("/inbox/team", person=person, error=problem, notice=None if problem else "Saved.")


@router.post("/inbox/team/assistant")
def team_assistant(on: str = Form("0"), person: str = Form(""), db: Session = Depends(get_db)):
    settings = get_settings(db)
    settings.team_auto_reply = on == "1"
    db.commit()
    return _back("/inbox/team", person=person,
                 notice="The assistant now answers the team alone when you taught the answer." if settings.team_auto_reply
                 else "The assistant only prepares answers: you send them.")


@router.get("/inbox/team/count")
def team_count(db: Session = Depends(get_db)):
    return {"count": team_messages.unread_count(db)}


# ------------------------------------------------------------------
# A professor's or a team member's own side
# ------------------------------------------------------------------

@router.get("/account/messages", response_class=HTMLResponse)
def my_messages(request: Request, db: Session = Depends(get_db)):
    me = _me(request)
    if me.is_admin:
        return RedirectResponse("/inbox/team", status_code=303)
    if not me.viewing_as:              # an admin looking as them reads nothing in their place
        team_messages.member_read(db, me)
    mine = team_messages.for_member(db, me)
    from app.services import course_questions

    waiting = course_questions.waiting_for(db, mine["key"])
    return templates.TemplateResponse(request, "my_messages.html", {
        "active_page": "messages", "messages": mine["messages"], "person_key": mine["key"],
        "questions": {row.batch or row.id: row.id for row in waiting},
        # For each question: who asks, earlier answers to send in one tap, whether it is about their own work, the ways.
        "helps": course_questions.help_for(db, waiting),
        "accept_files": __import__("app.services.email_files", fromlist=["ACCEPT_DOCUMENTS"]).ACCEPT_DOCUMENTS,
        "notice": request.query_params.get("notice"), "error": request.query_params.get("error"),
    })


@router.post("/account/messages")
def my_messages_write(request: Request, body: str = Form(""), db: Session = Depends(get_db)):
    me = _me(request)
    if me.is_admin:
        return RedirectResponse("/inbox/team", status_code=303)
    if not body.strip():
        return _back("/account/messages", error="Write your message first.")
    team_messages.member_write(db, me, body)
    return _back("/account/messages", notice="Sent to the centre.")


@router.post("/account/messages/question/{row_id}/answer")
def answer_candidate(row_id: str, request: Request, body: str = Form(""), reword: str = Form(""), keep: str = Form(""),
                     keep_shown: str = Form(""), reuse: str = Form(""), ways: str = Form("asked"), back: str = Form(""),
                     files: list[UploadFile] = File(default=[]), db: Session = Depends(get_db)):
    """A professor answers a candidate's question the centre sent them: the answer goes to the candidate (the way they
    asked, or by email, WhatsApp or both), and is learnt when they keep it for the next candidates."""
    from app.models.team_message import TeamMessage
    from app.services import course_questions

    me = _me(request)
    back = back if back in ("/account/messages", "/teacher/space") else "/account/messages"
    row = db.get(TeamMessage, row_id)
    if row is None or row.person != team_messages.key_of_user(me) or row.question_message_id is None:
        raise HTTPException(status_code=404, detail="Question not found")
    if row.answered_at is not None:
        return _back(back, error="This question was already answered.")
    if not body.strip():
        return _back(back, error="Write your answer first.")
    attached = []
    chosen = [upload for upload in files if upload is not None and upload.filename]
    if chosen:
        # A file with the answer: only when the admin lets this class's candidates receive files.
        from app.models import Candidate
        from app.services import course_requests, email_files

        candidate = db.get(Candidate, row.question_candidate_id)
        _, its_class = course_questions.class_of(db, candidate) if candidate is not None else (None, None)
        if not course_requests.allowed(its_class):
            return _back(back, error="The admin has not allowed files for this class's candidates: send your answer without the file.")
        try:
            attached = [email_files.save_upload(db, filename=upload.filename, data=upload.file.read(), purpose="attachment")
                        for upload in chosen[:email_files.MAX_ATTACHMENTS]]
            email_files.check_total(attached)
        except ValueError as error:
            db.rollback()
            return _back(back, error=str(error))
    try:
        course_questions.answer(db, row, body, professor_name=me.name, reword=reword == "1",
                                keep=(keep == "1") if keep_shown else None, reuse_id=reuse or None, ways=ways, files=attached or None)
    except ValueError as error:
        db.rollback()
        return _back(back, error=str(error))
    return _back(back, notice="Your answer was sent to the candidate.")


@router.post("/teacher/answers/{answer_id}")
def change_what_was_learnt(answer_id: str, request: Request, action: str = Form(""), question: str = Form(""), answer: str = Form(""),
                           db: Session = Depends(get_db)):
    """What was learnt from one answer, changed by the professor who wrote it or by the admin: corrected, no longer
    given by itself, given again, or kept for the next candidates."""
    from app.models.professor_answer import ProfessorAnswer
    from app.services import course_questions

    me = _me(request)
    row = db.get(ProfessorAnswer, answer_id)
    mine = bool(me.professor_id) and row is not None and row.professor_id == me.professor_id
    if row is None or not (mine or me.is_admin):
        raise HTTPException(status_code=404, detail="Answer not found")
    back = f"/professors/{row.professor_id}#answers" if me.is_admin and not mine else "/teacher/space#answers"
    try:
        done = course_questions.change_learnt(db, row, action=action, question=question.strip(), answer_text=answer.strip())
    except ValueError as error:
        db.rollback()
        return _back(back, error=str(error))
    return _back(back, notice={"save": "Changed: the next candidates who ask it get this answer.",
                               "stop": "It is no longer given by itself: the question goes to the professor again.",
                               "again": "It is given by itself again to the candidates who ask the same.",
                               "keep": "Kept: the next candidates of the program who ask the same get it by itself.",
                               "kept": "It was already kept."}.get(done, "Done."))


@router.get("/account/messages/count")
def my_messages_count(request: Request, db: Session = Depends(get_db)):
    me = auth.current(request)
    if me is None or not me.id or me.is_admin:
        return JSONResponse({"count": 0})
    return {"count": team_messages.member_unread(db, me)}
