"""Certificates of completion: a PDF in the centre's colours with a QR code; anyone who scans it (an employer, a
school) opens /certificate/<code> and reads whether it is genuine and what it says. Given once per registration,
when its class is over and the program is paid in full (services/after_sessions.py sends it)."""
from __future__ import annotations

import io
import secrets
from datetime import datetime

from sqlalchemy.orm import Session

ACCENT = "#a42c67"
GOLD = "#d4a017"


def _code() -> str:
    """Short enough to type, long enough never to be guessed: 9A-XXXX-XXXX-XXXX."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "9A-" + "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(3))


def of_registration(db: Session, registration_id: str):
    from app.models.after_session import Certificate

    return db.query(Certificate).filter(Certificate.registration_id == registration_id).first()


def by_code(db: Session, code: str):
    from app.models.after_session import Certificate

    code = (code or "").strip().upper()
    if len(code) < 10:
        return None
    return db.query(Certificate).filter(Certificate.code == code).first()


def link_of(db: Session, certificate) -> str:
    from app.services.settings_service import public_base_url

    return f"{public_base_url(db)}/certificate/{certificate.code}"


def _hours(db: Session, class_group) -> float | None:
    """The hours of the sessions the class had (each session's start to its end)."""
    from app.models.classsession import ClassSession
    from app.services import meetings

    total = 0.0
    for session in db.query(ClassSession).filter(ClassSession.class_group_id == class_group.id).all():
        try:
            start, end = meetings.hours_of(session, class_group)
        except Exception:
            continue
        if end > start:
            total += (end - start).total_seconds() / 3600
    return round(total, 1) if total else None


def issue(db: Session, registration):
    """The certificate of this registration, made once (the same one when asked again)."""
    from app.models.after_session import Certificate
    from app.services import email_templates
    from app.services.schedule_utils import class_end_dt, class_start_dt

    found = of_registration(db, registration.id)
    if found is not None:
        return found
    group = registration.class_group
    candidate = registration.candidate
    certificate = Certificate(code=_code(), registration_id=registration.id, candidate_id=registration.candidate_id,
                              full_name=(candidate.full_name or candidate.email or "").strip(), program_name=email_templates.program_name_of(registration),
                              class_name=group.name if group is not None else None,
                              started_on=class_start_dt(group) if group is not None else None,
                              ended_on=class_end_dt(group) if group is not None else None,
                              hours=_hours(db, group) if group is not None else None)
    while by_code(db, certificate.code) is not None:
        certificate.code = _code()
    db.add(certificate)
    db.flush()
    return certificate


def _date_fr(value) -> str:
    from app.services.schedule_utils import format_date_fr

    return format_date_fr(value.date() if isinstance(value, datetime) else value) if value else ""


def _font_for(text: str) -> tuple[str, str]:
    """(font, text as drawn): Helvetica for Latin names; a Windows font, shaped right to left, for Arabic ones."""
    try:
        text.encode("cp1252")
        return "Helvetica-Bold", text
    except UnicodeEncodeError:
        pass
    from pathlib import Path

    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    for name, file in (("Arial-Cert", "arialbd.ttf"), ("Arial-Cert", "arial.ttf"), ("Segoe-Cert", "segoeuib.ttf")):
        path = Path("C:/Windows/Fonts") / file
        if path.is_file():
            try:
                if name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(name, str(path)))
                try:
                    import arabic_reshaper
                    from bidi.algorithm import get_display

                    text = get_display(arabic_reshaper.reshape(text))
                except Exception:
                    pass
                return name, text
            except Exception:
                continue
    return "Helvetica-Bold", text.encode("cp1252", "replace").decode("cp1252")


def pdf(db: Session, certificate) -> bytes:
    """The certificate: landscape A4, a double frame, the name large, the program, the dates and hours, the QR code."""
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfgen import canvas as pdf_canvas

    from app.services import brand, program_pdf
    from app.services.settings_service import get_settings

    centre = brand.view(get_settings(db))["name"]
    width, height = landscape(A4)
    out = io.BytesIO()
    page = pdf_canvas.Canvas(out, pagesize=(width, height))
    page.setTitle(f"Certificat — {certificate.full_name}")
    accent, gold, ink, muted = HexColor(ACCENT), HexColor(GOLD), HexColor("#241a38"), HexColor("#77718c")
    page.setFillColor(HexColor("#fffdf8"))
    page.rect(0, 0, width, height, stroke=0, fill=1)
    page.setStrokeColor(accent)
    page.setLineWidth(5)
    page.roundRect(22, 22, width - 44, height - 44, 18, stroke=1, fill=0)
    page.setStrokeColor(gold)
    page.setLineWidth(1.2)
    page.roundRect(34, 34, width - 68, height - 68, 12, stroke=1, fill=0)
    program_pdf._logo(page, width / 2 - 26, height - 120, 52, ACCENT)
    page.setFillColor(accent)
    page.setFont("Helvetica-Bold", 13)
    page.drawCentredString(width / 2, height - 140, centre.upper())
    page.setFillColor(ink)
    page.setFont("Helvetica-Bold", 34)
    page.drawCentredString(width / 2, height - 192, "CERTIFICAT DE FORMATION")
    page.setFillColor(muted)
    page.setFont("Helvetica", 13)
    page.drawCentredString(width / 2, height - 222, "Ce certificat atteste que")
    font, name = _font_for(certificate.full_name)
    page.setFillColor(accent)
    page.setFont(font, program_pdf._fit(name, font, 38, width - 200, 18))
    page.drawCentredString(width / 2, height - 272, name)
    page.setStrokeColor(gold)
    page.setLineWidth(1)
    page.line(width / 2 - 170, height - 284, width / 2 + 170, height - 284)
    page.setFillColor(muted)
    page.setFont("Helvetica", 13)
    page.drawCentredString(width / 2, height - 312, "a suivi avec succès la formation")
    page.setFillColor(ink)
    page.setFont("Helvetica-Bold", program_pdf._fit(certificate.program_name, "Helvetica-Bold", 24, width - 220, 12))
    page.drawCentredString(width / 2, height - 344, certificate.program_name)
    facts = []
    if certificate.started_on and certificate.ended_on:
        facts.append(f"du {_date_fr(certificate.started_on)} au {_date_fr(certificate.ended_on)}")
    if certificate.hours:
        facts.append(f"{certificate.hours:g} heures de formation")
    if facts:
        page.setFillColor(muted)
        page.setFont("Helvetica", 12)
        page.drawCentredString(width / 2, height - 370, " · ".join(facts))
    # The QR code that proves it, with its code written under it.
    link = link_of(db, certificate)
    widget = QrCodeWidget(link)
    left, bottom, right, top = widget.getBounds()
    side = 92
    drawing = Drawing(side, side, transform=[side / (right - left), 0, 0, side / (top - bottom), 0, 0])
    drawing.add(widget)
    renderPDF.draw(drawing, page, width - 74 - side, 58)
    page.setFillColor(muted)
    page.setFont("Helvetica", 7.5)
    page.drawCentredString(width - 74 - side / 2, 48, f"Vérifier : {certificate.code}")
    page.setFont("Helvetica", 11)
    page.setFillColor(ink)
    page.drawString(74, 92, f"Délivré le {_date_fr(certificate.issued_at or datetime.utcnow())}")
    page.setStrokeColor(muted)
    page.line(74, 78, 260, 78)
    page.setFont("Helvetica", 9)
    page.setFillColor(muted)
    page.drawString(74, 64, f"Pour {centre}")
    page.showPage()
    page.save()
    return out.getvalue()


def file_of(db: Session, certificate):
    """The certificate's PDF as a file an email carries (made once)."""
    from app.models.email_file import EmailFile
    from app.services import email_files

    if certificate.file_id:
        found = db.get(EmailFile, certificate.file_id)
        if found is not None and email_files.read_bytes(found):
            return found
    safe = "".join(char for char in certificate.full_name if char.isalnum() or char in " -_").strip().replace(" ", "-") or "certificat"
    file = email_files.save_generated(db, filename=f"Certificat-{safe}.pdf", content_type="application/pdf", data=pdf(db, certificate))
    certificate.file_id = file.id
    db.flush()
    return file
