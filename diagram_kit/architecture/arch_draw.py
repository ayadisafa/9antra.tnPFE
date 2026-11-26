"""The physical architecture (UML deployment diagram) and the logical architecture (layers and packages) of 9antra, each
on an A4 landscape page (PNG 300 dpi, SVG, PDF). The PlantUML code of both is beside this file (physical.puml,
logical.puml). The figures (routes, services, tables, jobs) are counted from the code each time.

    python arch_draw.py
"""
from __future__ import annotations

import glob
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "sequences"))

import seqdraw as sd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon  # noqa: E402


def figures() -> dict:
    app = os.path.join(ROOT, "app")
    routers = [p for p in glob.glob(os.path.join(app, "api", "*.py")) if not p.endswith("__init__.py")]
    routes = sum(len(re.findall(r"@(?:router|public)\.(?:get|post|put|delete|patch)\(", open(p, encoding="utf-8").read())) for p in routers)
    services = [p for p in glob.glob(os.path.join(app, "services", "*.py")) if not p.endswith("__init__.py")]
    try:
        tables = sqlite3.connect(f"file:{os.path.join(ROOT, 'app.db')}?mode=ro", uri=True).execute(
            "select count(*) from sqlite_master where type='table'").fetchone()[0]
    except sqlite3.Error:
        tables = "?"
    jobs = len(re.findall(r"scheduler\.add_job\(", open(os.path.join(app, "scheduler", "jobs.py"), encoding="utf-8").read()))
    return {"routers": len(routers), "routes": routes, "services": len(services), "tables": tables, "jobs": jobs,
            "templates": len(glob.glob(os.path.join(app, "templates", "*.html"))),
            "models": sum(len(re.findall(r"^class \w+", open(p, encoding="utf-8").read(), re.M)) for p in glob.glob(os.path.join(app, "models", "*.py")))}


def box(sheet, x, y, w, h, title, lines=(), fill=sd.FILL, edge=sd.PUR, size=6.6, title_size=7.4, stereo=None, node=False, z=3):
    """A rounded box (or a UML node, a 3-D box) with a bold title and its lines."""
    ax = sheet.ax
    if node:
        d = 3.0
        ax.add_patch(Polygon([(x, y), (x + d, y - d), (x + w + d, y - d), (x + w, y)], closed=True, fc="#E4DDF7", ec=edge, lw=0.9, zorder=z))
        ax.add_patch(Polygon([(x + w, y), (x + w + d, y - d), (x + w + d, y + h - d), (x + w, y + h)], closed=True, fc="#D9D0F2", ec=edge,
                             lw=0.9, zorder=z))
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="square,pad=0", fc=fill, ec=edge, lw=0.9, zorder=z))
    else:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.6", fc=fill, ec=edge, lw=0.9, zorder=z))
    ty = y + 3.4
    if stereo:
        sheet.text(x + w / 2, ty - 0.6, f"«{stereo}»", size - 0.8, sd.MUTED, ha="center", z=z + 1)
        ty += 2.6
    for row in sd.wrap(title, w - 4, title_size, True):
        sheet.text(x + w / 2, ty, row, title_size, sd.TXT, ha="center", bold=True, z=z + 1)
        ty += title_size * sd.PT * 1.3
    ty += 0.8
    lh = size * sd.PT * 1.3
    for line in lines:
        for k, row in enumerate(sd.wrap(line, w - 5.5, size)):
            sheet.text(x + 2.6 + (1.6 if k else 0), ty, ("• " if not k else "") + row, size, sd.TXT, z=z + 1)
            ty += lh
    return ty


def arrow(sheet, start, end, label=None, dashed=False, both=False, size=5.8, rad=0.0, at=0.5, z=6):
    style = "<|-|>" if both else "-|>"
    sheet.ax.add_patch(FancyArrowPatch(start, end, arrowstyle=f"{style},head_length=1.8,head_width=0.9", mutation_scale=1.0,
                                       connectionstyle=f"arc3,rad={rad}", color=sd.LINE, lw=0.7, ls=(0, (3, 2)) if dashed else "-",
                                       fc=sd.LINE, zorder=z))
    if label:
        mx, my = start[0] + (end[0] - start[0]) * at, start[1] + (end[1] - start[1]) * at
        for k, row in enumerate(label.split("\n")):
            sheet.text(mx, my + (k - (label.count("\n")) / 2) * size * sd.PT * 1.25, row, size, sd.MUTED, ha="center", z=z + 2, bg="white")


def physical(f) -> sd.Sheet:
    sheet = sd.Sheet(True)
    top = sheet.header("9antra · Architecture", "UML deployment diagram", "Physical architecture: what runs where",
                       [("One Windows PC at the centre runs the whole application; people reach it with a browser, candidates by email, "
                         "WhatsApp and SMS; a few cloud services are called over HTTPS.", 7.2, sd.TXT)])
    W = sheet.W
    # People
    box(sheet, 10, top + 6, 54, 40, "Admin, team, professors", [
        "Web browser on the PC, or on a phone (same Wi-Fi, or Tailscale HTTPS)",
        "Pages, forms, live updates (Server-Sent Events)",
        "Installable app: manifest + service worker, Web Push"], node=True, stereo="device")
    box(sheet, 10, top + 60, 54, 38, "Candidates and visitors", [
        "Their email, WhatsApp and phone (SMS)",
        "Public pages by link: level check, weekly answers, rating, review, start month, certificate",
        "The 9antra.tn registration form"], node=True, stereo="device")
    box(sheet, 10, top + 112, 54, 30, "Android phone (optional)", ["SMS gateway app: sends and receives the SMS",
                                                                    "iPhone: Shortcuts reads what to send"], node=True, stereo="device")
    # The PC
    px, py, pw, ph = 80, top + 2, 128, 150
    box(sheet, px, py, pw, ph, "The centre's PC", ["Windows 11 · Python 3.11"], fill="#FBFAFF", node=True, stereo="node", title_size=8.6)
    box(sheet, px + 4, py + 20, 62, 66, f"uvicorn :8000 → FastAPI application", [
        f"{f['routers']} routers, {f['routes']} routes (pages, forms, JSON, webhooks)",
        f"{f['templates']} Jinja2 page templates, Bootstrap 5",
        f"{f['services']} service modules (business rules, assistants)",
        "LangGraph orchestrator of the assistants",
        f"APScheduler in the same process: {f['jobs']} jobs (10 s to 1 h)",
        "Background threads for slow work (emails, files)",
        "SQLAlchemy 2.0 ORM"], stereo="executionEnvironment", size=6.2)
    box(sheet, px + 70, py + 20, 54, 30, "app.db", [f"SQLite file, {f['tables']} tables", "PostgreSQL possible (DATABASE_URL)"],
        stereo="database", size=6.2)
    box(sheet, px + 70, py + 54, 54, 32, "Files on disk", ["data/: email files, program icons, social pictures, website feedback",
                                                          "_backups/: a checked copy every day (+ a second folder)"], stereo="folder", size=6.2)
    box(sheet, px + 4, py + 90, 62, 28, "Ollama :11434", ["llama3.2, the local model: writes questions, proposals, translations",
                                                          "never decides alone"], stereo="executionEnvironment", size=6.2)
    box(sheet, px + 70, py + 90, 54, 28, "Models in the process", ["sentence-transformers (MiniLM, multilingual mpnet): meaning search",
                                                                   "RapidOCR (ONNX): receipts; Windows OCR: pictures"], stereo="library", size=6.0)
    box(sheet, px + 4, py + 122, 62, 24, "Test copy (when started)", ["uvicorn :8010, its own SQLite in data/test_copy",
                                                                      "fake email, WhatsApp, SMS: nothing leaves"], stereo="executionEnvironment", size=6.0)
    box(sheet, px + 70, py + 122, 54, 24, "Tailscale", ["private HTTPS address for the phones (tailscale serve → :8000)"],
        stereo="executionEnvironment", size=6.0)
    # Cloud
    cx, cw = 224, W - 224 - 10
    services = [
        ("Google Gemini API", ["gemini-3.5-flash / flash-lite, free keys in turn; Google Search"]),
        ("Firebase Firestore", ["registrations of the 9antra.tn form (live listener)"]),
        ("Gmail", ["SMTP smtp.gmail.com:465 (SSL) to send", "IMAP to read, each minute"]),
        ("WhatsApp Cloud API (Meta)", ["send; messages come by webhook /whatsapp"]),
        ("Facebook Graph · LinkedIn", ["the page's posts and picture"]),
        ("Web Push services", ["notifications to the phones (VAPID)"]),
        ("Public web", ["9antra.tn, job boards, news feeds (RSS), GitHub, dev.to, Hacker News"]),
    ]
    y = top + 2
    centres = []
    for title, lines in services:
        end = box(sheet, cx, y, cw, 19, title, lines, stereo="cloud service", size=5.9, title_size=6.8)
        centres.append((cx, y + 9.5))
        y += 21.5
    # Links
    app_left, app_right = (px + 4, py + 50), (px + pw, py + 40)
    arrow(sheet, (64, top + 26), (px + 4, py + 40), "HTTP(S), SSE", both=True)
    arrow(sheet, (64, top + 79), (px + 4, py + 60), "links (HTTP)\nemail, WhatsApp, SMS", both=True)
    arrow(sheet, (64, top + 127), (px + 4, py + 75), "HTTP (local network)", both=True)
    for (x, yc) in centres:
        arrow(sheet, (px + pw + 3, min(max(yc, py + 6), py + ph - 4)), (x, yc), None, both=True)
    # Inside the PC: the application and what it uses.
    arrow(sheet, (px + 66, py + 34), (px + 70, py + 34), both=True)
    sheet.text(px + 68, py + 31, "SQL", 5.4, sd.MUTED, ha="center", z=7)
    arrow(sheet, (px + 66, py + 70), (px + 70, py + 70), both=True)
    sheet.text(px + 68, py + 67, "files", 5.4, sd.MUTED, ha="center", z=7)
    arrow(sheet, (px + 30, py + 86), (px + 30, py + 90), both=True)
    sheet.text(px + 38, py + 88, "HTTP :11434", 5.4, sd.MUTED, z=7, bg="white")
    arrow(sheet, (px + 62, py + 86), (px + 74, py + 90), both=True)
    sheet.text(px + 70, py + 87.3, "in-process", 5.4, sd.MUTED, z=7, bg="white")
    sheet.text(px + pw + 8, py + ph + 4, "HTTPS from the application (and webhooks back)", 5.8, sd.MUTED)
    sheet.footer("Notation: 3-D box = node (a machine or a device); «executionEnvironment» = a running server or process; «database», «folder», "
                 "«library» = what it holds; «cloud service» = called over the internet. Arrows: who talks to whom, and how.", "Physical architecture")
    return sheet


def logical(f) -> sd.Sheet:
    sheet = sd.Sheet(True)
    top = sheet.header("9antra · Architecture", "Layers and packages", "Logical architecture: a modular, layered monolith",
                       [("One FastAPI application in layers (Model-View-Controller on the server): pages and routes, then the services that "
                         "hold every rule, then the data. Assistants, the scheduler and the outside services plug into the service layer.",
                         7.2, sd.TXT)])
    W = sheet.W
    left, right = 12, W - 60
    bands = [
        ("Presentation (View)", f"{f['templates']} Jinja2 templates rendered on the server · Bootstrap 5 + icons · small JavaScript per page · live "
                                "updates (SSE /events/stream) · installable app (manifest, service worker) · English, French, Arabic, Tunisian"),
        ("Access and routing (Controller)", f"{f['routers']} FastAPI routers, {f['routes']} routes · sessions by cookie, roles admin / team member / professor, "
                                            "permissions per part · public pages by token · webhooks (WhatsApp, SMS)"),
    ]
    y = top + 2
    for title, text in bands:
        box(sheet, left, y, right - left, 16, title, [text], fill="#F5F3FF", size=6.4, title_size=7.6)
        y += 19
    # Services: the packages
    box(sheet, left, y, right - left, 70, f"Services (Model: the rules) · {f['services']} modules", [], fill="#FBFAFF", size=6.2, title_size=7.8)
    packages = [
        ("Registrations & payments", "candidate_service, payment_service, payment_proofs, monthly, enrollment_service, registration_requests, next_start"),
        ("Programs, classes & professors", "class_service, absences, replacements, class_takes, professor_space, program_setup, market"),
        ("Learning follow-up", "level_check, weekly_questions, session_check, course_questions, course_requests, after_sessions, program_feedback"),
        ("Communication", "email_assistant, whatsapp_inbox, channels, email_templates, team_messages, reminders, knowledge_service"),
        ("Administration, website & market", "auth, access, settings_service, translations, website_sync, journal, backups, control_room, sandbox"),
    ]
    pw_ = (right - left - 8) / len(packages)
    for k, (title, mods) in enumerate(packages):
        box(sheet, left + 4 + k * pw_, y + 10, pw_ - 3, 32, title, [mods], fill=sd.FILL, size=5.6, title_size=6.6)
    box(sheet, left + 4, y + 45, right - left - 8, 22, "AI assistants", [
        "orchestrator (LangGraph graph: read → first step by rules → agent → consult → finish) · Yasmine for the team, the email assistant "
        "for candidates · one agent per program · cloud reader (Gemini) answering only from the facts its read-only lookups return, every "
        "figure checked · local model (Ollama) for writing jobs · meaning search (sentence-transformers) over the knowledge"],
        fill="#EEF6FF", edge="#2563EB", size=5.8, title_size=6.8)
    y += 73
    box(sheet, left, y, (right - left) / 2 - 2, 22, "Background work", [f"APScheduler, {f['jobs']} jobs: reminders (10 s), classes and mailbox "
                                                                       "(1 min), questions (10 min), knowledge and news (30 min), payments, market, backup (1 h)"],
        fill="#F5F3FF", size=5.9, title_size=7.0)
    box(sheet, left + (right - left) / 2 + 2, y, (right - left) / 2 - 2, 22, "Data access", [
        f"SQLAlchemy 2.0 ORM · {f['models']} model classes in app/models + tables kept by services · {f['tables']} tables · "
        "SQLite (PostgreSQL possible) · new columns added at start"], fill="#F5F3FF", size=5.9, title_size=7.0)
    box(sheet, left, y + 26, right - left, 16, "Storage", [f"app.db (SQLite, {f['tables']} tables) · data/: email files, icons, social "
                                                         "pictures, website feedback · _backups/: one checked copy a day · the test copy's own "
                                                         "data in data/test_copy"], fill="#F0FDF4", edge="#15803D", size=6.0, title_size=7.0)
    arrow(sheet, (left + (right - left) * 0.75, y + 22), (left + (right - left) * 0.75, y + 26.5))
    # Integrations column
    box(sheet, right + 4, top + 2, W - right - 14, y + 42 - top - 2, "Integrations (adapters)", [
        "email: smtplib, imaplib (Gmail)", "WhatsApp Cloud API", "SMS: Android phone gateway", "Firebase (firebase-admin)", "Gemini (HTTPS)",
        "Ollama (local)", "Facebook, LinkedIn", "Web Push (VAPID)", "9antra.tn, job boards, RSS", "PDF (reportlab), OCR, pictures (Pillow)"],
        fill="#FFF7ED", edge="#D97706", size=5.9, title_size=7.0)
    mid = (left + right) / 2
    for y0, y1 in ((top + 18, top + 21), (top + 37, top + 40)):
        arrow(sheet, (mid, y0), (mid, y1 + 0.5))
    arrow(sheet, (mid, top + 2 + 19 * 2 + 70), (mid, top + 2 + 19 * 2 + 73.5))
    arrow(sheet, (right, top + 70), (right + 4, top + 70), both=True)
    sheet.footer("Each layer only calls the one below it: templates are filled by the routes, routes call services, services hold the rules "
                 "and use the data access and the adapters. The scheduler calls the same services as the pages.", "Logical architecture")
    return sheet


def main():
    from matplotlib.backends.backend_pdf import PdfPages

    f = figures()
    out = os.path.join(HERE, "out")
    os.makedirs(out, exist_ok=True)
    with PdfPages(os.path.join(out, "9antra_architecture_A4.pdf")) as pdf:
        for name, make in (("physical_architecture", physical), ("logical_architecture", logical)):
            make(f).save(os.path.join(out, name + ".png"), os.path.join(out, name + ".svg"), pdf)
            print("  drawn", name)
    print("figures:", f)


if __name__ == "__main__":
    main()
