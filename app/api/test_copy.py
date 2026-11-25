"""The test copy (services/sandbox.py).

In the real application (admin): /system/test-copy says what it is, starts it (python -m app.sandbox_run, on port
8010), says when it is ready, opens it, and stops it.
In the test copy (admin): /test-copy writes as any sample person, shows everything it “sent”, runs the automatic work
now, and makes the sample centre again. These pages do not exist in the real application.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import auth, sandbox
from app.template_context import notification_context

router = APIRouter(tags=["Test copy"])
templates = Jinja2Templates(directory="app/templates", context_processors=[notification_context])
_PID = os.path.join(sandbox.FOLDER, "running.pid")
_LOG = os.path.join(sandbox.FOLDER, "log.txt")


def _admin(request: Request):
    user = auth.current(request)
    if user is None or not user.is_admin:
        raise HTTPException(status_code=403, detail="Only the admin opens the test copy.")
    return user


def _back(url: str, **query) -> RedirectResponse:
    query = {key: value for key, value in query.items() if value}
    return RedirectResponse(url + ("?" + urlencode(query) if query else ""), status_code=303)


def _running(port: int = sandbox.PORT) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def _address(request: Request) -> str:
    host = (request.url.hostname or "127.0.0.1")
    return f"{request.url.scheme}://{host}:{sandbox.PORT}/"


# ------------------------------------------------------------------
# In the real application
# ------------------------------------------------------------------

@router.get("/system/test-copy", response_class=HTMLResponse)
def about_test_copy(request: Request):
    _admin(request)
    if sandbox.ON:
        return RedirectResponse("/test-copy", status_code=303)
    return templates.TemplateResponse(request, "test_copy.html", {
        "active_page": "system", "mode": "real", "running": _running(), "starting": os.path.exists(_PID) and not _running(),
        "address": _address(request), "port": sandbox.PORT,
        "notice": request.query_params.get("notice"), "error": request.query_params.get("error"),
    })


@router.get("/system/test-copy/status")
def test_copy_status(request: Request):
    _admin(request)
    return JSONResponse({"running": _running(), "address": _address(request)})


@router.post("/system/test-copy/start")
def start_test_copy(request: Request, fresh: str = Form("")):
    _admin(request)
    if sandbox.ON:
        return RedirectResponse("/test-copy", status_code=303)
    if _running():
        return _back("/system/test-copy", notice="The test copy is already open.")
    os.makedirs(sandbox.FOLDER, exist_ok=True)
    arguments = [sys.executable, "-m", "app.sandbox_run"] + (["--fresh"] if fresh == "1" else [])
    flags = (getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)) if os.name == "nt" else 0
    with open(_LOG, "ab") as log:
        process = subprocess.Popen(arguments, cwd=sandbox.PROJECT, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                   creationflags=flags, close_fds=True)
    with open(_PID, "w", encoding="utf-8") as handle:
        handle.write(str(process.pid))
    return _back("/system/test-copy", notice="The test copy is starting: about a minute. This page opens it when it is ready.")


@router.post("/system/test-copy/stop")
def stop_test_copy(request: Request):
    _admin(request)
    if sandbox.ON:
        return RedirectResponse("/test-copy", status_code=303)
    try:
        pid = int(open(_PID, encoding="utf-8").read().strip())
    except (OSError, ValueError):
        pid = None
    if pid:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            try:
                os.kill(pid, 15)
            except OSError:
                pass
    try:
        os.remove(_PID)
    except OSError:
        pass
    return _back("/system/test-copy", notice="The test copy is closed. Its sample centre stays for next time.")


# ------------------------------------------------------------------
# In the test copy
# ------------------------------------------------------------------

def _copy_only(request: Request):
    if not sandbox.ON:
        raise HTTPException(status_code=404, detail="Not found")
    return _admin(request)


@router.get("/test-copy", response_class=HTMLResponse)
def test_copy_page(request: Request, db: Session = Depends(get_db)):
    _copy_only(request)
    from app.services import sandbox_world

    test_key = request.query_params.get("test") or ""
    ready = sandbox.prepared(db, test_key) if test_key else None
    people = sandbox.people(db)
    chosen = request.query_params.get("as") or (ready or {}).get("who") or (people[0]["key"] if people else "")
    return templates.TemplateResponse(request, "test_copy.html", {
        "active_page": "system", "mode": "copy", "people": people, "chosen": chosen,
        "way": request.query_params.get("way") or (ready or {}).get("way") or "email",
        "text": request.query_params.get("text") or (ready or {}).get("text") or "",
        "subject": (ready or {}).get("subject") or "Question", "ready": ready, "test_key": test_key,
        "sent": sandbox.sent(), "passwords": sandbox_world.PASSWORDS, "professor_login": sandbox_world.PROFESSORS[0]["email"],
        "member_login": f"ines@{sandbox.DOMAIN}",
        "notice": request.query_params.get("notice"), "error": request.query_params.get("error"),
    })


@router.get("/test-copy/sent.json")
def test_copy_sent(request: Request, after: int = 0):
    _copy_only(request)
    rows = sandbox.sent(after=after)
    return JSONResponse({"rows": [{**row, "at": row["at"].strftime("%H:%M:%S")} for row in rows]})


@router.post("/test-copy/write")
def test_copy_write(request: Request, who: str = Form(""), way: str = Form("email"), text: str = Form(""), subject: str = Form(""),
                    test: str = Form(""), file: UploadFile | None = File(default=None), db: Session = Depends(get_db)):
    _copy_only(request)
    upload = None
    if file is not None and file.filename:
        data = file.file.read()
        if data:
            upload = (file.filename, file.content_type or "application/octet-stream", data)
    try:
        done = sandbox.write_as(db, who, way, text, subject=subject, upload=upload)
    except ValueError as error:
        db.rollback()
        return _back("/test-copy", error=str(error), test=test, **{"as": who}, way=way, text=text)
    return _back("/test-copy", notice=done + " The answer appears in “What it sent” in a few seconds.", test=test, **{"as": who}, way=way)


@router.post("/test-copy/jobs")
def test_copy_jobs(request: Request):
    _copy_only(request)
    sandbox.run_jobs()
    return _back("/test-copy", notice="The automatic work runs now: reminders, classes, questions. What goes out appears below.")


@router.post("/test-copy/fresh")
def test_copy_fresh(request: Request, db: Session = Depends(get_db)):
    _copy_only(request)
    made = sandbox.rebuild(db)
    return _back("/test-copy", notice=f"A new sample centre: {made['candidates']} candidates, {made['classes']} classes.")


@router.post("/test-copy/sent/clear")
def test_copy_clear(request: Request):
    _copy_only(request)
    sandbox.clear_sent()
    return _back("/test-copy", notice="“What it sent” is empty.")
