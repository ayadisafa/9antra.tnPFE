"""Draws UML use case diagrams written in PlantUML's text language on A4 pages, with seqdraw's page and look.

Read from PlantUML (the same files open in PlantUML itself):
    actor "Admin" as A                        an actor: those declared BEFORE the rectangle stand on the left,
                                              those declared AFTER it on the right
    rectangle "9antra" { ... }                the system's boundary, holding the use cases
    usecase "Record a payment" as U1          a use case (inside the rectangle)
    A --> U1     A -- U1                      an actor takes part in a use case
    U1 .> U2 : <<include>>                    one use case includes (or <<extend>>s) another
    B --|> A                                  an actor is a kind of another (generalisation)
    ' covers: / ' scenario:                   for the page's header (comments for PlantUML)
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sequences"))

import seqdraw as sd  # noqa: E402
from matplotlib.patches import Ellipse, FancyArrowPatch, FancyBboxPatch  # noqa: E402

RX_ACTOR = re.compile(r'^actor\s+(?:"([^"]+)"|(\w+))(?:\s+as\s+(\w+))?')
RX_CASE = re.compile(r'^usecase\s+(?:"([^"]+)"|\(([^)]+)\))\s+as\s+(\w+)')
RX_LINK = re.compile(r"^(\w+)\s*(-->|--|->|\.>|\.\.>|--\|>|<\|--)\s*(\w+)\s*(?::\s*(.*))?$")


def parse(text: str) -> dict:
    d = {"title": "", "meta": {}, "left": [], "right": [], "cases": [], "links": [], "relations": [], "kinds": [], "system": "9antra"}
    names, inside, seen_rect = {}, False, False
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        if s.startswith("'"):
            m = re.match(r"'\s*(\w+)\s*:\s*(.*)$", s)
            if m:
                d["meta"][m.group(1).lower()] = m.group(2).strip()
            continue
        if s.startswith(("@", "!", "skinparam", "left to right", "top to bottom", "hide")):
            continue
        if s.startswith("title "):
            d["title"] = s[6:].strip()
            continue
        m = re.match(r'^rectangle\s+"([^"]+)"', s)
        if m:
            d["system"], inside, seen_rect = m.group(1), True, True
            continue
        if s == "}":
            inside = False
            continue
        m = RX_ACTOR.match(s)
        if m:
            label = (m.group(1) or m.group(2)).replace("\\n", "\n")
            alias = m.group(3) or m.group(2) or label
            names[alias] = label
            (d["right"] if seen_rect else d["left"]).append(alias)
            continue
        m = RX_CASE.match(s)
        if m:
            d["cases"].append((m.group(3), (m.group(1) or m.group(2)).replace("\\n", " ")))
            continue
        m = RX_LINK.match(s)
        if m:
            a, arrow, b, label = m.groups()
            if arrow in ("--|>",):
                d["kinds"].append((a, b))
            elif arrow == "<|--":
                d["kinds"].append((b, a))
            elif arrow in (".>", "..>"):
                d["relations"].append((a, b, (label or "").strip()))
            else:
                d["links"].append((a, b))
            continue
        raise ValueError(f"not understood: {s}")
    d["names"] = names
    return d


def draw(d: dict, header: dict, footer: dict, size: float = 8.4):
    """One A4 page: actors left and right, the system's rectangle in the middle with its use cases."""
    for attempt in range(8):
        sheet = sd.Sheet(False)
        top = sheet.header(header["left"], header["right"], header["title"], header["lines"])
        try:
            _layout(sheet, d, top, size)
        except sd.TooBig:
            sd.plt.close(sheet.fig)
            size -= 0.4
            continue
        sheet.footer(footer["left"], footer["right"])
        return sheet, size
    raise sd.TooBig(header["title"])


def _sides(d):
    """Each actor on the side whose column its use cases will fill, the two sides kept about even; an actor that is a
    kind of another stands with it. Returns (left actors, right actors, left column, right column)."""
    names = d["left"] + d["right"]
    cases_of = {name: [b if a == name else a for a, b in d["links"] if name in (a, b)] for name in names}
    side = {}
    total = {"left": 0, "right": 0}
    for name in sorted(names, key=lambda item: -len(cases_of[item])):
        if name in side:
            continue
        chosen = "left" if total["left"] <= total["right"] else "right"
        group = [name] + [child for child, parent in d["kinds"] if parent == name] + [parent for child, parent in d["kinds"] if child == name]
        for member in group:
            if member in names and member not in side:
                side[member] = chosen
                total[chosen] += len(cases_of[member])
    left = [name for name in names if side.get(name) == "left"]
    right = [name for name in names if side.get(name) == "right"]
    known = dict(d["cases"])
    placed, columns = set(), {"left": [], "right": []}
    for where_, actors in (("left", left), ("right", right)):
        for name in actors:
            for case in cases_of[name]:
                if case in known and case not in placed:
                    columns[where_].append(case)
                    placed.add(case)
    for case, _label in d["cases"]:
        if case not in placed:
            # Not taken by an actor: next to the use case it is tied to, else the shorter column.
            tied = [b if a == case else a for a, b, _l in d["relations"] if case in (a, b)]
            where_ = next((key for key in ("left", "right") for other in tied if other in columns[key]),
                          "left" if len(columns["left"]) <= len(columns["right"]) else "right")
            columns[where_].append(case)
            placed.add(case)
    return left, right, columns["left"], columns["right"]


def _layout(sheet, d, top, size):
    ax = sheet.ax
    left_x, right_x = sd.MARGIN + 13, sheet.W - sd.MARGIN - 13
    left_actors, right_actors, left_cases, right_cases = _sides(d)
    d = {**d, "left": left_actors, "right": right_actors}
    box_x0 = sd.MARGIN + (30 if left_actors else 6)
    box_x1 = sheet.W - sd.MARGIN - (30 if right_actors else 6)
    labels = dict(d["cases"])
    single = len(d["cases"]) <= 7 or not (left_cases and right_cases)
    stacks = [left_cases + right_cases] if single else [left_cases, right_cases]
    col_w = (box_x1 - box_x0 - 8) / len(stacks)
    ell_w = min(col_w - 6, 64 if len(stacks) == 2 else 80)
    lh = size * sd.PT * 1.22

    def height(case):
        return max(len(sd.wrap(labels[case], ell_w * 0.74, size)) * lh + 5.0, 11.0)

    gap = 3.2
    box_y0 = top + 2
    bottom = sheet.H - 14
    longest = max(sum(height(case) for case in stack) + gap * (len(stack) - 1) for stack in stacks)
    if box_y0 + longest + 16 > bottom:
        raise sd.TooBig()
    most = max(len(stack) for stack in stacks)
    gap += min((bottom - box_y0 - longest - 16) / max(most, 1), 9.0)
    heights = [sum(height(case) for case in stack) + gap * (len(stack) - 1) for stack in stacks]
    box_y1 = box_y0 + max(heights) + 16
    ax.add_patch(FancyBboxPatch((box_x0, box_y0), box_x1 - box_x0, box_y1 - box_y0, boxstyle="round,pad=0,rounding_size=2",
                                fc="#FBFAFF", ec=sd.GREY, lw=1.0, zorder=1))
    sheet.text((box_x0 + box_x1) / 2, box_y0 + 4.5, d["system"], size + 1.2, sd.TXT, ha="center", bold=True, z=3)
    where = {}
    for column, stack in enumerate(stacks):
        cx = box_x0 + 4 + col_w * (column + 0.5)
        y = box_y0 + 11 + (max(heights) - heights[column]) / 2        # a shorter column sits in the middle
        for case in stack:
            h = height(case)
            cy = y + h / 2
            ax.add_patch(Ellipse((cx, cy), ell_w, h, fc=sd.FILL, ec=sd.PUR, lw=0.9, zorder=4))
            lines = sd.wrap(labels[case], ell_w * 0.74, size)
            for k, line in enumerate(lines):
                sheet.text(cx, cy - (len(lines) - 1) * lh / 2 + k * lh, line, size, sd.TXT, ha="center", z=5)
            where[case] = (cx, cy, ell_w / 2, h / 2)
            y += h + gap

    def edge(alias, toward_x, toward_y):
        cx, cy, rx, ry = where[alias]
        dx, dy = toward_x - cx, toward_y - cy
        scale = 1.0 / max(((dx / rx) ** 2 + (dy / ry) ** 2) ** 0.5, 1e-6)
        return cx + dx * scale, cy + dy * scale

    actors = {}
    for side, names, x in (("left", d["left"], left_x), ("right", d["right"], right_x)):
        if not names:
            continue
        linked = []
        for name in names:
            ys = [where[b][1] for a, b in d["links"] if a == name and b in where] + [where[a][1] for a, b in d["links"] if b == name and a in where]
            linked.append(sum(ys) / len(ys) if ys else None)
        slots = len(names)
        span_top, span_bottom = box_y0 + 6, box_y1 - 18
        for k, name in enumerate(names):
            wanted = linked[k] if linked[k] is not None else span_top + (span_bottom - span_top) * (k + 0.5) / slots
            actors[name] = [x, wanted]
        order = sorted(names, key=lambda name: actors[name][1])
        for k in range(1, len(order)):                       # keep actors apart
            if actors[order[k]][1] - actors[order[k - 1]][1] < 26:
                actors[order[k]][1] = actors[order[k - 1]][1] + 26
        for name in names:
            actors[name][1] = min(max(actors[name][1], box_y0 + 8), sheet.H - 30)
    for name, (x, y_mid) in actors.items():
        figure_top = y_mid - 9
        sd._icon(sheet, "actor", x, figure_top)
        for k, line in enumerate(d["names"][name].split("\n")):
            sheet.text(x, figure_top + 12.6 + k * lh, line, size, sd.TXT, ha="center", z=6, bg="white")
        actors[name] = (x, y_mid - 2)
    for a, b in d["links"]:
        actor, case = (a, b) if a in actors else (b, a)
        if actor not in actors or case not in where:
            continue
        ax_, ay = actors[actor]
        ex, ey = edge(case, ax_, ay)
        start_x = ax_ + (4 if ax_ < ex else -4)
        sheet.line([start_x, ex], [ay, ey], sd.LINE, 0.7, z=3)
    for child, parent in d["kinds"]:
        if child in actors and parent in actors:
            (x0, y0), (x1, y1) = actors[child], actors[parent]
            ax.add_patch(FancyArrowPatch((x0, y0 - 6 if y0 > y1 else y0 + 9), (x1, y1 + 9 if y0 > y1 else y1 - 6),
                                         arrowstyle="-|>,head_length=2.2,head_width=1.2", mutation_scale=1.0, color=sd.LINE,
                                         lw=0.7, fc="white", zorder=3))
    for a, b, label in d["relations"]:
        if a not in where or b not in where:
            continue
        (xa, ya, rxa, rya), (xb, yb, rxb, ryb) = where[a], where[b]
        same_column = abs(xa - xb) < 1
        if same_column:
            start, end = (xa + rxa * 0.92, ya), (xb + rxb * 0.92, yb)
            style = "arc3,rad=-0.45" if yb > ya else "arc3,rad=0.45"
        else:
            start, end = edge(a, xb, yb), edge(b, xa, ya)
            style = "arc3,rad=0.0"
        ax.add_patch(FancyArrowPatch(start, end, connectionstyle=style, arrowstyle="->,head_length=1.8,head_width=0.9",
                                     mutation_scale=1.0, color=sd.MUTED, lw=0.7, ls=(0, (2.4, 1.6)), zorder=3.5))
        mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
        if same_column:
            mx += 7
        sheet.text(mx, my, label.replace("<<", "«").replace(">>", "»"), size - 1.2, sd.MUTED, ha="center", italic=True, z=6, bg="white")
