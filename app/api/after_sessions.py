"""After the sessions (services/after_sessions.py): the candidate's page to rate a session (from the QR code sent after
it), the page anyone opens from a certificate's QR code to check it, and the class page's buttons to send the review
QR codes and the certificates now."""
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.classgroup import ClassGroup
from app.services import after_sessions, brand, certificates
from app.services.settings_service import get_settings
from app.services.ui_words import t as _t

router = APIRouter(tags=["After the sessions"])
# Opened without signing in (the link is the candidate's alone, or the certificate's code): nothing of the admin's pages.
templates = Jinja2Templates(directory="app/templates")
_HEADERS = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer"}


def _rate_page(request: Request, db: Session, row, *, done: bool = False, error: str = "", status_code: int = 200):
    from app.models import Candidate, ClassGroup as Group
    from app.models.classsession import ClassSession
    from app.services.schedule_utils import format_date_fr

    context = {"app_name": brand.view(get_settings(db))["name"], "row": row, "done": done, "error": error}
    if row is not None:
        session = db.get(ClassSession, row.session_id)
        group = db.get(Group, row.class_group_id)
        candidate = db.get(Candidate, row.candidate_id) if row.candidate_id else None
        context.update({"first": ((candidate.full_name or "").split() or [""])[0] if candidate else "",
                        "topic": (session.topic if session else None) or "Séance", "day": format_date_fr(session.session_date) if session else "",
                        "class_name": group.name if group else ""})
    return templates.TemplateResponse(request=request, name="session_rate.html", context=context, status_code=status_code, headers=_HEADERS)


@router.get("/rate/{token}", response_class=HTMLResponse)
def rate_page(token: str, request: Request, db: Session = Depends(get_db)):
    """A GET only shows the stars (mail scanners open every link); the rating is a POST."""
    row = after_sessions.rating_by_token(db, token)
    return _rate_page(request, db, row, status_code=200 if row is not None else 404)


@router.post("/rate/{token}")
def rate(token: str, request: Request, stars: str = Form(""), words: str = Form(""), db: Session = Depends(get_db)):
    row = after_sessions.rating_by_token(db, token)
    if row is None:
        return _rate_page(request, db, None, status_code=404)
    try:
        after_sessions.save_rating(db, row, stars, words)
    except ValueError as error:
        return _rate_page(request, db, row, error=str(error), status_code=400)
    return _rate_page(request, db, row, done=True)


@router.get("/certificate/{code}", response_class=HTMLResponse)
def check_certificate(code: str, request: Request, db: Session = Depends(get_db)):
    """What a certificate's QR code opens: genuine or not, and what it says."""
    from app.services.schedule_utils import format_date_fr

    certificate = certificates.by_code(db, code)
    context = {"app_name": brand.view(get_settings(db))["name"], "certificate": certificate, "code": (code or "").upper()[:40]}
    if certificate is not None:
        context.update({"started": format_date_fr(certificate.started_on.date()) if certificate.started_on else "",
                        "ended": format_date_fr(certificate.ended_on.date()) if certificate.ended_on else "",
                        "issued": format_date_fr(certificate.issued_at.date()) if certificate.issued_at else ""})
    return templates.TemplateResponse(request=request, name="certificate_check.html", context=context,
                                      status_code=200 if certificate is not None else 404, headers=_HEADERS)


def _class(db: Session, class_id: str) -> ClassGroup:
    group = db.get(ClassGroup, class_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Class not found")
    return group


def _back(class_id: str, **params) -> RedirectResponse:
    query = urlencode({key: value for key, value in params.items() if value})
    return RedirectResponse(f"/classes/{class_id}" + (f"?{query}" if query else "") + "#opinions", status_code=303)


@router.post("/classes/{class_id}/review-qr")
def send_review_qr(class_id: str, db: Session = Depends(get_db)):
    """The review QR code, now, to the class's candidates who have not given their review (and its link to the professor)."""
    group = _class(db, class_id)
    count = after_sessions.review_qr(db, group, after_sessions.class_registrations(db, group), manual=True)
    return _back(class_id, notice=_t("The review QR code went to {0} candidates; their professor got the class's link.", count) if count
                 else _t("Everyone has given their review already, or nobody could be reached."))


@router.post("/classes/{class_id}/session-qr")
def send_session_qr(class_id: str, db: Session = Depends(get_db)):
    """The rating QR code of the class's last session, now, to each candidate who was there (each press sends again)."""
    from app.services.schedule_utils import format_date_fr

    group = _class(db, class_id)
    count, session = after_sessions.session_qr_now(db, group)
    if session is None:
        return _back(class_id, error=_t("No session of this class has ended yet: the rating QR code goes after one."))
    return _back(class_id, notice=_t("The rating QR code of the session of {0} went to {1} candidates.", format_date_fr(session.session_date), count) if count
                 else _t("Nobody could be reached: everyone was marked absent, or has no email."))


@router.post("/classes/{class_id}/certificates")
def send_certificates(class_id: str, db: Session = Depends(get_db)):
    """The certificates, now, to each candidate of the class who completed it and paid in full (once each)."""
    group = _class(db, class_id)
    last = after_sessions.last_session(db, group)
    sent = owing = 0
    for registration in after_sessions.class_registrations(db, group):
        why = after_sessions.may_have_certificate(registration, last.session_date if last else None)
        if why == "owes":
            owing += 1
            continue
        if why or registration.candidate is None:
            continue
        message = after_sessions.certificate_once(db, registration, manual=True)
        sent += bool(message is not None and message.status in ("sent", "to_send", "in_letter"))
    note = _t("{0} certificates sent.", sent) + (" " + _t("{0} still owe a payment: theirs goes when they pay.", owing) if owing else "")
    return _back(class_id, notice=note)
