"""QR codes drawn here (the encoder of ReportLab, the picture by Pillow), for the emails: a page in the browser draws its
own (opinion_qr.html); an email carries the picture inside itself."""
from __future__ import annotations

import io

from sqlalchemy.orm import Session


def matrix(text: str) -> list[list[bool]]:
    """The QR code of a text, as rows of dark (True) and light modules."""
    from reportlab.graphics.barcode import qrencoder

    code = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
    code.addData(text)
    code.make()
    size = code.getModuleCount()
    return [[bool(code.isDark(row, column)) for column in range(size)] for row in range(size)]


def png(text: str, *, module: int = 8, border: int = 4) -> bytes:
    """A PNG of the QR code: black on white, a quiet border around it (phones read it better)."""
    from PIL import Image, ImageDraw

    rows = matrix(text)
    size = (len(rows) + 2 * border) * module
    picture = Image.new("RGB", (size, size), "white")
    draw = ImageDraw.Draw(picture)
    for y, row in enumerate(rows):
        for x, dark in enumerate(row):
            if dark:
                left, top = (x + border) * module, (y + border) * module
                draw.rectangle([left, top, left + module - 1, top + module - 1], fill="black")
    out = io.BytesIO()
    picture.save(out, "PNG", optimize=True)
    return out.getvalue()


def email_picture(db: Session, text: str, name: str = "qr-code.png"):
    """The QR code of a link as a picture an email carries (email_files), ready to show in its text."""
    from app.services import email_files

    data = png(text)
    side = (len(matrix(text)) + 8) * 8
    return email_files.save_generated(db, filename=name, content_type="image/png", data=data, is_image=True, width=side, height=side)
