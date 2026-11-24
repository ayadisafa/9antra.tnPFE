"""The calendar a candidate opens from “one program at a time”: the months of the program they follow, and the month
their new program starts if they stop after each one. No sign-in (the link is theirs alone). A GET only shows it
(mail scanners open every link); the choice is a POST. See services/next_start.py."""
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import brand, next_start
from app.services.settings_service import get_settings

router = APIRouter(tags=["Next program"])
templates = Jinja2Templates(directory="app/templates")
_HEADERS = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer"}


def _page(request: Request, db: Session, registration, *, done: dict | None = None, status_code: int = 200):
    context = {"app_name": brand.view(get_settings(db))["name"], "registration": registration, "done": done}
    if registration is not None:
        view = next_start.calendar(db, registration)
        current = view.get("current")
        context.update({"first": ((registration.candidate.full_name or "").split() or [""])[0], "program": registration.program_name or "",
                        "current_program": current.program_name if current is not None else "", **view})
        if done is not None:
            context.update({"done_from": next_start.day_label(done["row"]["from"]), "done_until": next_start.day_label(done["row"]["until"]),
                            "done_class": done["class"].name})
    return templates.TemplateResponse(request=request, name="start_calendar.html", context=context, status_code=status_code, headers=_HEADERS)


@router.get("/start/{token}", response_class=HTMLResponse)
def calendar_page(token: str, request: Request, db: Session = Depends(get_db)):
    registration = next_start.by_token(db, token)
    if registration is None or not next_start.open_now(db, registration):
        return _page(request, db, None, status_code=404)
    return _page(request, db, registration)


@router.post("/start/{token}")
def choose(token: str, request: Request, after: int = Form(0), db: Session = Depends(get_db)):
    registration = next_start.by_token(db, token)
    if registration is None or not next_start.open_now(db, registration):
        return _page(request, db, None, status_code=404)
    try:
        done = next_start.choose(db, registration, after)
    except ValueError:
        db.rollback()
        done = None
    if done is None:
        return _page(request, db, None, status_code=404)
    db.refresh(registration)
    return _page(request, db, registration, done=done)
