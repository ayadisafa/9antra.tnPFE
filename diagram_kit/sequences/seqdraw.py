"""Draws UML sequence diagrams written in PlantUML's text language on A4 pages (PNG 300 dpi, SVG, and one PDF).

The .puml files stay plain PlantUML: they also open in any PlantUML tool (VS Code extension, IntelliJ, plantuml.com).
This file reads the part of PlantUML the 9antra diagrams use and draws it with Matplotlib, so nothing else needs
to be installed:

    participants   actor, boundary, control, entity, database, participant, collections, queue  ("Label" as Alias)
    messages       A -> B : call (waits)   A ->> B : sent without waiting   A --> B : answer   A -> A : to itself
                   "++" after the target starts its activation, "--" ends the sender's; "return label" answers the
                   last call
    activations    activate X / deactivate X
    fragments      alt / else / opt / loop / par / break / critical / group ... end
    notes          note over A[, B] : text   note left of A : text   note right of A : text   (or several lines + end note)
    others         ref over A, B : text   == divider ==   ... delay ...   |||   autonumber   title   newpage

Comment lines "' covers: key, key" and "' scenario: text" are read for the page's header (PlantUML ignores them).
"""
from __future__ import annotations

import math
import re
from functools import lru_cache

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.font_manager import FontProperties, findfont  # noqa: E402
from matplotlib.patches import Circle, Ellipse, FancyBboxPatch, Polygon, Rectangle  # noqa: E402
from matplotlib.textpath import TextToPath  # noqa: E402


def _font() -> str:
    for family in ("Segoe UI", "Calibri", "DejaVu Sans"):
        try:
            findfont(FontProperties(family=family), fallback_to_default=False)
            return family
        except Exception:
            continue
    return "DejaVu Sans"


FONT = _font()
plt.rcParams["font.family"] = FONT
plt.rcParams["svg.fonttype"] = "none"
plt.rcParams["pdf.fonttype"] = 42

PUR, FILL, HEAD, GREY, TXT, LINE, MUTED = "#6D28D9", "#F5F3FF", "#EDE9FE", "#9CA3AF", "#1F2937", "#374151", "#6B7280"
NOTE_FILL, NOTE_EDGE, FRAG = "#FFFBEB", "#D97706", "#6B7280"
PT = 25.4 / 72                      # millimetres in a point
A4 = (210.0, 297.0)                 # portrait, millimetres
MARGIN = 11.0
BAR_HALF, BAR_STEP = 1.05, 1.15     # activation bar half width, shift of a nested bar

KINDS = ("actor", "boundary", "control", "entity", "database", "participant", "collections", "queue")
RX_PART = re.compile(r'^(' + "|".join(KINDS) + r')\s+(?:"([^"]+)"|(\w+))(?:\s+as\s+(\w+))?(?:\s*<<.*?>>)?(?:\s*#\w+)?\s*$')
RX_MSG = re.compile(r"^(\w+)\s*(-->>|->>|-->|->)\s*(\w+)\s*(\+\+|--|\*\*|!!)?\s*(\+\+|--)?\s*(?::\s*(.*))?$")
RX_NOTE = re.compile(r"^(?:note|hnote|rnote)\s+(over|left of|right of)\s+([\w ,]+?)\s*(?::\s*(.*))?$")
RX_REF = re.compile(r"^ref\s+over\s+([\w ,]+?)\s*(?::\s*(.*))?$")
RX_FRAG = re.compile(r"^(alt|opt|loop|par|break|critical|group)\b\s*(.*)$")


# ------------------------------------------------------------------
# Reading
# ------------------------------------------------------------------

class Diagram:
    def __init__(self):
        self.title = ""
        self.parts: list[dict] = []
        self.alias: dict[str, int] = {}
        self.pages: list[list[tuple]] = [[]]
        self.meta: dict[str, str] = {}
        self.autonumber = False

    def part(self, alias: str, label: str | None = None, kind: str = "participant") -> int:
        if alias not in self.alias:
            self.alias[alias] = len(self.parts)
            self.parts.append({"alias": alias, "label": label or alias, "kind": kind})
        return self.alias[alias]


def _clean(text: str) -> str:
    text = (text or "").replace("\\n", "\n")
    text = re.sub(r"</?(b|i|u|s|color[^>]*|size[^>]*|font[^>]*)>", "", text)
    return text.replace("**", "").replace("//", "").strip()


def parse(source: str) -> Diagram:
    d = Diagram()
    lines = source.splitlines()
    i = 0
    events = d.pages[0]

    def block(end_words):
        nonlocal i
        out = []
        while i < len(lines):
            line = lines[i].strip()
            i += 1
            if line.lower() in end_words:
                break
            out.append(line)
        return "\n".join(out)

    while i < len(lines):
        s = lines[i].strip()
        i += 1
        if not s:
            continue
        if s.startswith("'"):
            m = re.match(r"'\s*(\w+)\s*:\s*(.*)$", s)
            if m:
                key, value = m.group(1).lower(), m.group(2).strip()
                d.meta[key] = (d.meta[key] + ", " + value) if key in d.meta and key == "covers" else value
            continue
        low = s.lower()
        if low.startswith(("@start", "@end", "skinparam", "!", "hide ", "show ", "scale ", "header", "footer", "legend", "endlegend")):
            if low.startswith("skinparam") and s.rstrip().endswith("{"):
                while i < len(lines) and lines[i].strip() != "}":
                    i += 1
                i += 1
            continue
        if low.startswith("title "):
            d.title = _clean(s[6:])
            continue
        if low.startswith("autonumber"):
            d.autonumber = True
            continue
        if low.startswith("newpage"):
            events = []
            d.pages.append(events)
            continue
        m = RX_PART.match(s)
        if m:
            kind, label, name, alias = m.groups()
            d.part(alias or name or label, _clean(label or name), kind)
            continue
        if low.startswith(("activate ", "deactivate ")):
            word, who = s.split(None, 1)
            events.append((word.lower(), d.part(who.strip())))
            continue
        if low.startswith("return"):
            events.append(("return", _clean(s[6:].lstrip(" :"))))
            continue
        m = RX_FRAG.match(s)
        if m:
            events.append(("frag", m.group(1), _clean(m.group(2))))
            continue
        if low.startswith("else"):
            events.append(("else", _clean(s[4:])))
            continue
        if low == "end" or (low.startswith("end ") and low not in ("end note", "end ref")):
            events.append(("end",))
            continue
        m = RX_NOTE.match(s)
        if m:
            where, who, text = m.groups()
            if text is None:
                text = block(("end note", "endnote", "end hnote", "end rnote"))
            events.append(("note", where, [d.part(w.strip()) for w in who.split(",")], _clean(text)))
            continue
        m = RX_REF.match(s)
        if m:
            who, text = m.groups()
            if text is None:
                text = block(("end ref", "endref"))
            events.append(("ref", [d.part(w.strip()) for w in who.split(",")], _clean(text)))
            continue
        if s.startswith("==") and s.endswith("=="):
            events.append(("divider", _clean(s.strip("= "))))
            continue
        if s.startswith("..."):
            events.append(("delay", _clean(s.strip(". "))))
            continue
        if s.startswith("||"):
            n = re.findall(r"\d+", s)
            events.append(("space", float(n[0]) / 3.78 if n else 4.0))
            continue
        m = RX_MSG.match(s)
        if m:
            a, arrow, b, mod1, mod2, text = m.groups()
            events.append(("msg", d.part(a), arrow, d.part(b), {mod1, mod2} - {None}, _clean(text or "")))
            continue
        raise ValueError(f"line {i}: not understood: {s}")
    return d


# ------------------------------------------------------------------
# Text sizes
# ------------------------------------------------------------------

_T2P = TextToPath()


@lru_cache(maxsize=200000)
def text_w(text: str, size: float, bold: bool = False) -> float:
    """Width in millimetres."""
    if not text:
        return 0.0
    prop = FontProperties(family=FONT, size=size, weight="bold" if bold else "normal")
    w, _h, _d = _T2P.get_text_width_height_descent(text, prop, ismath=False)
    return w * PT


def _split_long(word: str, width: float, size: float, bold: bool) -> list[str]:
    if text_w(word, size, bold) <= width:
        return [word]
    pieces, cur = [], ""
    for part in re.split(r"(?<=[._/,])|(?<=\()(?!\))", word):
        if cur and text_w(cur + part, size, bold) > width:
            pieces.append(cur)
            cur = part
        else:
            cur += part
    if cur:
        pieces.append(cur)
    return pieces


def wrap(text: str, width: float, size: float, bold: bool = False) -> list[str]:
    out = []
    for para in (text or "").split("\n"):
        line = ""
        words = [p for w in para.split(" ") if w for p in _split_long(w, width, size, bold)]
        for w in words:
            cand = f"{line} {w}" if line else w
            if not line or text_w(cand, size, bold) <= width:
                line = cand
            else:
                out.append(line)
                line = w
        out.append(line)
    return out or [""]


# ------------------------------------------------------------------
# Drawing
# ------------------------------------------------------------------

class TooBig(Exception):
    pass


class Sheet:
    """One A4 page: header, the diagram, footer."""

    def __init__(self, landscape: bool = False):
        self.W, self.H = (A4[1], A4[0]) if landscape else A4
        self.fig = plt.figure(figsize=(self.W / 25.4, self.H / 25.4))
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, self.W)
        self.ax.set_ylim(self.H, 0)
        self.ax.axis("off")

    def text(self, x, y, s, size, color=TXT, ha="left", va="center", bold=False, italic=False, z=6, bg=None):
        kw = {}
        if bg:
            kw["bbox"] = dict(boxstyle="square,pad=0.08", fc=bg, ec="none")
        self.ax.text(x, y, s, fontsize=size, color=color, ha=ha, va=va, fontweight="bold" if bold else "normal",
                     style="italic" if italic else "normal", zorder=z, **kw)

    def line(self, xs, ys, color=LINE, lw=0.7, dash=None, z=4):
        self.ax.plot(xs, ys, color=color, lw=lw, ls=(0, dash) if dash else "-", zorder=z, solid_capstyle="butt")

    def header(self, top_left: str, top_right: str, title: str, lines: list[tuple[str, float, str]]):
        W = self.W
        self.text(MARGIN, 6.5, top_left, 6.2, MUTED)
        self.text(W - MARGIN, 6.5, top_right, 6.2, MUTED, ha="right")
        self.line([MARGIN, W - MARGIN], [9.0, 9.0], GREY, 0.5)
        y = 14.0
        for row in wrap(title, W - 2 * MARGIN, 12.0, True):
            self.text(W / 2, y, row, 12.0, TXT, ha="center", bold=True)
            y += 5.4
        y += 0.4
        for text, size, color in lines:
            for row in wrap(text, W - 2 * MARGIN - 6, size):
                self.text(W / 2, y, row, size, color, ha="center")
                y += size * PT * 1.35
            y += 0.6
        return y + 2.0

    def footer(self, left: str, right: str):
        W, H = self.W, self.H
        self.line([MARGIN, W - MARGIN], [H - 9.5, H - 9.5], GREY, 0.5)
        rows = wrap(left, W - 2 * MARGIN - 30, 5.6)
        y = H - 6.6
        for row in rows[:2]:
            self.text(MARGIN, y, row, 5.6, MUTED)
            y += 2.5
        self.text(W - MARGIN, H - 6.6, right, 6.2, MUTED, ha="right")

    def save(self, png: str | None, svg: str | None, pdf=None):
        if png:
            self.fig.savefig(png, dpi=300)
        if svg:
            self.fig.savefig(svg)
        if pdf is not None:
            pdf.savefig(self.fig)
        plt.close(self.fig)


def _arrowhead(sheet: Sheet, x, y, direction, filled, size=1.5):
    """direction +1 = pointing right, -1 = pointing left."""
    back = x - direction * size * 1.25
    if filled:
        sheet.ax.add_patch(Polygon([(x, y), (back, y - size * 0.5), (back, y + size * 0.5)], closed=True,
                                   fc=LINE, ec=LINE, lw=0.4, zorder=5))
    else:
        sheet.line([back, x, back], [y - size * 0.55, y, y + size * 0.55], LINE, 0.7, z=5)


def _down_arrowhead(sheet: Sheet, x, y, filled, size=1.5):
    if filled:
        sheet.ax.add_patch(Polygon([(x, y), (x - size * 0.5, y - size * 1.2), (x + size * 0.5, y - size * 1.2)], closed=True,
                                   fc=LINE, ec=LINE, lw=0.4, zorder=5))


def _icon(sheet: Sheet, kind: str, cx: float, top: float) -> float:
    """Draws the participant's UML icon; returns its height."""
    ax = sheet.ax
    if kind == "actor":
        r = 1.55
        ax.add_patch(Circle((cx, top + r), r, fc=FILL, ec=PUR, lw=0.9, zorder=6))
        body_top, body_bot = top + 2 * r, top + 2 * r + 3.6
        sheet.line([cx, cx], [body_top, body_bot], PUR, 0.9, z=6)
        sheet.line([cx - 2.6, cx + 2.6], [body_top + 1.2, body_top + 1.2], PUR, 0.9, z=6)
        sheet.line([cx - 2.2, cx, cx + 2.2], [body_bot + 2.6, body_bot, body_bot + 2.6], PUR, 0.9, z=6)
        return 2 * r + 3.6 + 2.6
    r = 2.6
    cy = top + r
    if kind == "boundary":
        ax.add_patch(Circle((cx + 1.0, cy), r, fc=FILL, ec=PUR, lw=0.9, zorder=6))
        sheet.line([cx - 3.4, cx - 3.4], [cy - r, cy + r], PUR, 0.9, z=6)
        sheet.line([cx - 3.4, cx + 1.0 - r], [cy, cy], PUR, 0.9, z=6)
        return 2 * r
    if kind == "control":
        ax.add_patch(Circle((cx, cy), r, fc=FILL, ec=PUR, lw=0.9, zorder=6))
        ax.add_patch(Polygon([(cx + 0.9, cy - r - 1.0), (cx - 0.5, cy - r), (cx + 0.9, cy - r + 1.0)], closed=False,
                             fill=False, ec=PUR, lw=0.9, zorder=7))
        return 2 * r
    if kind == "entity":
        ax.add_patch(Circle((cx, cy), r, fc=FILL, ec=PUR, lw=0.9, zorder=6))
        sheet.line([cx - r, cx + r], [cy + r + 0.15, cy + r + 0.15], PUR, 0.9, z=6)
        return 2 * r + 0.3
    if kind == "database":
        w, h, e = 5.4, 5.6, 1.5
        ax.add_patch(Rectangle((cx - w / 2, top + e / 2), w, h - e, fc=FILL, ec="none", zorder=6))
        sheet.line([cx - w / 2, cx - w / 2], [top + e / 2, top + h - e / 2], PUR, 0.9, z=6)
        sheet.line([cx + w / 2, cx + w / 2], [top + e / 2, top + h - e / 2], PUR, 0.9, z=6)
        ax.add_patch(Ellipse((cx, top + h - e / 2), w, e, fc=FILL, ec=PUR, lw=0.9, zorder=6))
        ax.add_patch(Ellipse((cx, top + e / 2), w, e, fc=FILL, ec=PUR, lw=0.9, zorder=7))
        return h
    if kind == "queue":
        ax.add_patch(FancyBboxPatch((cx - 3.2, top), 6.4, 4.2, boxstyle="round,pad=0,rounding_size=1.8", fc=FILL, ec=PUR, lw=0.9, zorder=6))
        return 4.2
    return 0.0


class Layout:
    """Draws one page of a diagram at one font size; raises TooBig if it does not fit."""

    def __init__(self, d: Diagram, events: list[tuple], sheet: Sheet, top: float, size: float, number_from: int, extra: float = 0.0):
        self.d, self.events, self.sh, self.top, self.s, self.extra = d, events, sheet, top, size, extra
        self.lh = size * PT * 1.28
        self.left, self.right = MARGIN + 1.0, sheet.W - MARGIN - 1.0
        self.bottom = sheet.H - 12.5
        self.n = number_from
        self.used = sorted({p for e in events for p in _people(e)} | set(range(len(d.parts))))

    # ---------- columns ----------
    def columns(self):
        s, parts = self.s, self.d.parts
        n = len(parts)
        self_room = [0.0] * n
        pair = [0.0] * max(n - 1, 1)
        for e in self.events:
            if e[0] == "msg":
                a, b, text = e[1], e[3], e[5]
                w = min(max((text_w(t, s) for t in text.split("\n")), default=0) + 4.0, 62.0)
                if a == b:
                    self_room[a] = max(self_room[a], min(w, 46.0) + 8.0)
                elif abs(a - b) == 1:
                    pair[min(a, b)] = max(pair[min(a, b)], w + 4.0)
            elif e[0] == "note" and e[1] == "right of":
                self_room[e[2][0]] = max(self_room[e[2][0]], 36.0)
        # The names on top may be smaller than the messages: the largest size at which they all fit side by side.
        for hs in [s + 0.4 - 0.3 * k for k in range(12)]:
            if hs < 5.6:
                raise TooBig()
            head = [min(max(text_w(w, hs) for w in p["label"].split("\n")), 34.0) + 3.0 for p in parts]
            least = [max(head[i] / 2 + head[i + 1] / 2 + 1.5, 15.0) for i in range(n - 1)]
            lpad, rpad = head[0] / 2 + 1.0, max(head[-1] / 2, min(self_room[-1], 30.0)) + 1.0
            avail = self.right - self.left - lpad - rpad
            if sum(least) <= avail:
                break
        self.hs = hs
        need = [max(least[i], pair[i], self_room[i] + 3.0) for i in range(n - 1)]
        total, floor = sum(need), sum(least)
        if n == 1:
            self.x = [(self.left + self.right) / 2]
        else:
            if total <= avail:
                gaps = [g + (avail - total) / (n - 1) for g in need]
            else:
                k = (avail - floor) / (total - floor)
                gaps = [lo + (g - lo) * k for lo, g in zip(least, need)]
            self.x = [self.left + lpad]
            for g in gaps:
                self.x.append(self.x[-1] + g)
        self.head_w = []
        for i in range(n):
            lo = self.x[i] - self.x[i - 1] if i else 2 * (self.x[0] - self.left)
            hi = self.x[i + 1] - self.x[i] if i < n - 1 else 2 * (self.right - self.x[i])
            self.head_w.append(max(min(lo, hi, 38.0) - 2.5, 14.0))

    # ---------- heads ----------
    def heads(self):
        sh, s = self.sh, self.hs
        lh = s * PT * 1.25
        blocks = []
        for i, p in enumerate(self.d.parts):
            rows = wrap(p["label"], self.head_w[i] - (2.4 if p["kind"] in ("participant", "collections") else 0), s)
            icon = {"actor": 10.2, "boundary": 5.2, "control": 5.2, "entity": 5.5, "database": 5.6, "queue": 4.2}.get(p["kind"], 0.0)
            text_h = len(rows) * lh + (2.4 if icon == 0 else 0)
            blocks.append((rows, icon, text_h))
        band = max(icon + (1.2 if icon else 0) + text_h for _r, icon, text_h in blocks)
        self.life_top = self.top + band
        for i, p in enumerate(self.d.parts):
            rows, icon, text_h = blocks[i]
            cx = self.x[i]
            y0 = self.life_top - text_h - (1.2 if icon else 0) - icon
            if icon:
                _icon(sh, p["kind"], cx, y0)
                ty = self.life_top - text_h
                for k, row in enumerate(rows):
                    sh.text(cx, ty + (k + 0.5) * lh, row, s, TXT, ha="center", bold=False, z=7)
            else:
                w = max(text_w(r, s) for r in rows) + 3.6
                ty = self.life_top - text_h
                if p["kind"] == "collections":
                    sh.ax.add_patch(Rectangle((cx - w / 2 + 0.8, ty - 0.8), w, text_h, fc=FILL, ec=PUR, lw=0.8, zorder=5))
                sh.ax.add_patch(FancyBboxPatch((cx - w / 2, ty), w, text_h, boxstyle="round,pad=0,rounding_size=0.8",
                                               fc=HEAD, ec=PUR, lw=0.9, zorder=6))
                for k, row in enumerate(rows):
                    sh.text(cx, ty + 1.2 + (k + 0.5) * lh, row, s, TXT, ha="center", z=7)

    # ---------- activations ----------
    def edge(self, p, toward):
        """x where an arrow leaves or reaches participant p's lifeline, from the side `toward` (+1 right, -1 left)."""
        depth = len(self.act[p])
        if depth == 0:
            return self.x[p]
        centre = self.x[p] + (depth - 1) * BAR_STEP
        return centre + toward * BAR_HALF

    def start(self, p, y, caller):
        self.act[p].append(y)
        self.calls.append((p, caller))

    def stop(self, p, y):
        if not self.act[p]:
            return
        level = len(self.act[p]) - 1
        y0 = self.act[p].pop()
        for k in range(len(self.calls) - 1, -1, -1):
            if self.calls[k][0] == p:
                del self.calls[k]
                break
        cx = self.x[p] + level * BAR_STEP
        self.sh.ax.add_patch(Rectangle((cx - BAR_HALF, y0), 2 * BAR_HALF, max(y - y0, 1.2), fc="white" if level else FILL,
                                       ec=PUR, lw=0.75, zorder=3 + level * 0.01))

    # ---------- fragments ----------
    def touch(self, x0, x1):
        for f in self.frags:
            f["x0"], f["x1"] = min(f["x0"], x0), max(f["x1"], x1)

    def label_block(self, cx, y, rows, number=None, ha="center"):
        s, lh = self.s, self.lh
        numw = text_w(f"{number}", s, True) + 1.0 if number is not None else 0.0
        widths = [text_w(r, s) for r in rows]
        xs = []
        for k, row in enumerate(rows):
            w = widths[k] + (numw if k == 0 else 0)
            x0 = cx - w / 2 if ha == "center" else cx
            yy = y + (k + 0.5) * lh
            if k == 0 and number is not None:
                self.sh.text(x0, yy, f"{number}", s, PUR, bold=True, z=7)
                self.sh.text(x0 + numw, yy, row, s, TXT, z=7, bg="white")
            else:
                self.sh.text(x0, yy, row, s, TXT, z=7, bg="white")
            xs += [x0, x0 + w]
        return (min(xs), max(xs)) if xs else (cx, cx)

    # ---------- the page ----------
    def run(self):
        sh, s, lh = self.sh, self.s, self.lh
        self.columns()
        self.heads()
        n = len(self.d.parts)
        self.act = {p: [] for p in range(n)}
        self.calls: list[tuple[int, int | None]] = []
        self.frags: list[dict] = []
        y = self.life_top + 3.0
        for e in self.events:
            kind = e[0]
            if kind in ("msg", "return"):
                if kind == "return":
                    if not self.calls:
                        raise ValueError("return without a call")
                    p, caller = self.calls[-1]
                    a, arrow, b, mods, text = p, "-->", caller if caller is not None else p, {"--"}, e[1]
                else:
                    _k, a, arrow, b, mods, text = e
                dashed, filled = arrow.startswith("--"), arrow in ("->",)
                number = None
                if self.d.autonumber:
                    number = self.n
                    self.n += 1
                if a == b:
                    room = (self.x[a + 1] - self.x[a] - 6.0) if a < n - 1 else (self.right - self.x[a] - 9.0)
                    rows = wrap(text, max(room, 42.0 if a < n - 1 else 16.0), s)
                    x_from = self.edge(a, +1)
                    lx0, lx1 = self.label_block(x_from + 2.2, y + 0.6, rows, number, ha="left")
                    y1 = y + 0.6 + len(rows) * lh + 0.5
                    y2 = y1 + 3.0
                    if "++" in mods:
                        self.start(b, y2 - 0.6, a)
                    x_to = self.edge(b, +1)
                    loop = max(x_from, x_to) + 5.5
                    sh.line([x_from, loop, loop, x_to], [y1, y1, y2, y2], LINE, 0.75, (3.2, 1.8) if dashed else None, z=4.5)
                    _arrowhead(sh, x_to, y2, -1, filled)
                    if "--" in mods:
                        self.stop(a, y2)
                    self.touch(min(x_from, lx0) - 1, max(loop, lx1) + 1)
                    y = y2 + 2.2
                else:
                    direction = 1 if self.x[b] > self.x[a] else -1
                    span = abs(self.x[b] - self.x[a])
                    rows = wrap(text, max(span - 4.0, 30.0), s)
                    arrow_y = y + 0.8 + len(rows) * lh + 0.4
                    x_from = self.edge(a, direction)
                    if "--" in mods:
                        self.stop(a, arrow_y)
                    if "++" in mods:
                        self.start(b, arrow_y, a)
                    x_to = self.edge(b, -direction)
                    lx0, lx1 = self.label_block((x_from + x_to) / 2, y + 0.6, rows, number)
                    sh.line([x_from, x_to], [arrow_y, arrow_y], LINE, 0.75, (3.2, 1.8) if dashed else None, z=4.5)
                    _arrowhead(sh, x_to, arrow_y, direction, filled)
                    if "!!" in mods:
                        sh.line([self.x[b] - 1.6, self.x[b] + 1.6], [arrow_y - 1.6, arrow_y + 1.6], "#B91C1C", 1.0, z=6)
                        sh.line([self.x[b] - 1.6, self.x[b] + 1.6], [arrow_y + 1.6, arrow_y - 1.6], "#B91C1C", 1.0, z=6)
                    self.touch(min(x_from, x_to, lx0) - 1, max(x_from, x_to, lx1) + 1)
                    y = arrow_y + 2.0
            elif kind == "activate":
                self.start(e[1], y - 0.4, None)
            elif kind == "deactivate":
                self.stop(e[1], y - 0.4)
            elif kind == "frag":
                y += 1.0
                self.frags.append({"kind": e[1], "guard": e[2], "top": y, "x0": 1e9, "x1": -1e9, "elses": [], "inner": 0})
                y += lh + 2.4
            elif kind == "else":
                if not self.frags:
                    raise ValueError("else outside a fragment")
                y += 0.8
                self.frags[-1]["elses"].append((y, e[1]))
                y += lh + 1.8
            elif kind == "end":
                if not self.frags:
                    raise ValueError("end outside a fragment")
                f = self.frags.pop()
                y += 1.0
                self.draw_frag(f, y)
                if self.frags:
                    self.frags[-1]["inner"] = max(self.frags[-1]["inner"], f["inner"] + 1)
                    self.touch(f["x0"], f["x1"])
                y += 1.6
            elif kind == "note":
                _k, where, who, text = e
                xs = [self.x[p] for p in who]
                if where == "over":
                    if len(who) > 1:
                        x0, x1 = min(xs) - 6.0, max(xs) + 6.0
                    else:
                        w = min(max(text_w(t, s) for t in text.split("\n")) + 5.0, 64.0)
                        x0, x1 = xs[0] - w / 2, xs[0] + w / 2
                elif where == "right of":
                    p = who[0]
                    room = (self.x[p + 1] - self.x[p] - 5.0) if p < n - 1 else (self.right - self.x[p] - 4.0)
                    w = min(max(text_w(t, s) for t in text.split("\n")) + 5.0, max(room, 24.0))
                    x0 = self.x[p] + 3.0
                    x1 = x0 + w
                else:
                    p = who[0]
                    room = (self.x[p] - self.x[p - 1] - 5.0) if p > 0 else (self.x[p] - self.left - 4.0)
                    w = min(max(text_w(t, s) for t in text.split("\n")) + 5.0, max(room, 24.0))
                    x1 = self.x[p] - 3.0
                    x0 = x1 - w
                x0, x1 = max(x0, self.left), min(x1, self.right)
                rows = wrap(text, x1 - x0 - 4.0, s)
                h = len(rows) * lh + 2.2
                y += 0.8
                fold = 1.8
                sh.ax.add_patch(Polygon([(x0, y), (x1 - fold, y), (x1, y + fold), (x1, y + h), (x0, y + h)], closed=True,
                                        fc=NOTE_FILL, ec=NOTE_EDGE, lw=0.7, zorder=6))
                sh.line([x1 - fold, x1 - fold, x1], [y, y + fold, y + fold], NOTE_EDGE, 0.6, z=6.5)
                for k, row in enumerate(rows):
                    sh.text(x0 + 2.0, y + 1.1 + (k + 0.5) * lh, row, s, TXT, z=7)
                self.touch(x0 - 1, x1 + 1)
                y += h + 1.8
            elif kind == "ref":
                _k, who, text = e
                xs = [self.x[p] for p in who]
                x0, x1 = max(min(xs) - 7.0, self.left), min(max(xs) + 7.0, self.right)
                rows = wrap(text, x1 - x0 - 6.0, s)
                th = lh + 1.4
                h = th + len(rows) * lh + 2.4
                y += 1.0
                sh.ax.add_patch(Rectangle((x0, y), x1 - x0, h, fc="white", ec=FRAG, lw=0.8, zorder=6))
                self._tab(x0, y, "ref", 6.1)
                for k, row in enumerate(rows):
                    sh.text((x0 + x1) / 2, y + th + 1.0 + (k + 0.5) * lh, row, s, TXT, ha="center", z=7)
                self.touch(x0 - 1, x1 + 1)
                y += h + 2.0
            elif kind == "divider":
                y += 2.4
                sh.line([self.left, self.right], [y - 0.45, y - 0.45], GREY, 0.6, z=5)
                sh.line([self.left, self.right], [y + 0.45, y + 0.45], GREY, 0.6, z=5)
                w = text_w(e[1], s, True) + 5.0
                sh.ax.add_patch(FancyBboxPatch(((self.left + self.right) / 2 - w / 2, y - lh / 2 - 0.6), w, lh + 1.2,
                                               boxstyle="round,pad=0,rounding_size=0.6", fc=HEAD, ec=PUR, lw=0.7, zorder=6))
                sh.text((self.left + self.right) / 2, y, e[1], s, TXT, ha="center", bold=True, z=7)
                y += lh / 2 + 3.4
            elif kind == "delay":
                y += 1.0
                if e[1]:
                    sh.text((self.left + self.right) / 2, y + lh / 2 + 0.4, e[1], s - 0.3, MUTED, ha="center", italic=True, z=7, bg="white")
                y += lh + 2.4
            elif kind == "space":
                y += e[1]
            if kind not in ("activate", "deactivate"):
                y += self.extra
            if y > self.bottom:
                raise TooBig()
        y += 2.0
        for p in range(n):
            while self.act[p]:
                self.stop(p, y)
        if self.frags:
            raise ValueError("a fragment has no end")
        for p in range(n):
            sh.line([self.x[p], self.x[p]], [self.life_top, y + 1.5], GREY, 0.7, (2.6, 1.8), z=2)
        if y + 1.5 > self.bottom:
            raise TooBig()
        return y

    def _tab(self, x0, y, word, w=None):
        s = self.s
        th = self.lh + 1.4
        w = w or text_w(word, s, True) + 4.0
        self.sh.ax.add_patch(Polygon([(x0, y), (x0 + w, y), (x0 + w, y + th - 1.4), (x0 + w - 1.4, y + th), (x0, y + th)], closed=True,
                                     fc=HEAD, ec=FRAG, lw=0.8, zorder=6.2))
        self.sh.text(x0 + 1.6, y + th / 2, word, s, TXT, bold=True, z=7)
        return w, th

    def draw_frag(self, f, bottom):
        pad = 3.0 + f["inner"] * 1.8
        x0 = max(f["x0"] - pad, self.left - 0.5)
        x1 = min(f["x1"] + pad, self.right + 0.5)
        word = f["kind"]
        tw = text_w(word, self.s, True) + 4.0
        guard = f"[{f['guard']}]" if f["guard"] and word != "group" else f["guard"]
        need = tw + text_w(guard, self.s) + 6.0
        if x1 - x0 < need:
            x1 = min(x0 + need, self.right + 0.5)
        self.sh.ax.add_patch(Rectangle((x0, f["top"]), x1 - x0, bottom - f["top"], fill=False, ec=FRAG, lw=0.85, zorder=5.5))
        w, th = self._tab(x0, f["top"], word)
        if guard:
            self.sh.text(x0 + w + 2.0, f["top"] + th / 2, guard, self.s, TXT, italic=True, z=7, bg="white")
        for yy, g in f["elses"]:
            self.sh.line([x0, x1], [yy, yy], FRAG, 0.7, (3.0, 2.0), z=5.5)
            if g:
                self.sh.text(x0 + 2.0, yy + self.lh * 0.62, f"[{g}]", self.s, TXT, italic=True, z=7, bg="white")
        self.touch(x0, x1)


def _people(e):
    if e[0] == "msg":
        return {e[1], e[3]}
    if e[0] in ("activate", "deactivate"):
        return {e[1]}
    if e[0] == "note":
        return set(e[2])
    if e[0] == "ref":
        return set(e[1])
    return set()


SIZES = [9.0, 8.7, 8.4, 8.1, 7.8, 7.5, 7.2, 6.9, 6.6, 6.3, 6.0, 5.7]
EXTRAS = [4.0, 3.0, 2.2, 1.5, 0.8, 0.0]          # millimetres added between rows when the page has room


def _attempt(d, events, header, number_from, size, extra, landscape):
    sheet = Sheet(landscape)
    top = sheet.header(header["left"], header["right"], header["title"], header["lines"])
    try:
        lay = Layout(d, events, sheet, top, size, number_from, extra)
        lay.run()
    except TooBig:
        plt.close(sheet.fig)
        return None, None
    return sheet, lay


def draw_page(d: Diagram, page: int, header: dict, footer: dict, number_from: int = 1):
    """Draws page `page` of the diagram on a new A4 sheet: the largest font size that fits, then the rows spread
    out when the page still has room. Returns (sheet, size, next number)."""
    events = d.pages[page]
    landscape = len(d.parts) >= 9
    for size in SIZES:
        sheet, lay = _attempt(d, events, header, number_from, size, 0.0, landscape)
        if sheet is None:
            continue
        plt.close(sheet.fig)
        for extra in EXTRAS:
            sheet, lay = _attempt(d, events, header, number_from, size, extra, landscape)
            if sheet is not None:
                sheet.footer(footer["left"], footer["right"])
                return sheet, size, lay.n
    raise TooBig(f"{header['title']}: does not fit on one A4 page even at {SIZES[-1]} pt; add a 'newpage'")
