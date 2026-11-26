"""Draws every sequence diagram of src/ on its own A4 page (PNG 300 dpi + SVG) and all of them in one PDF, with an
index first and, at the end, which diagram covers each test of the Control room.

    python make_sequences.py            draw everything into out/
    python make_sequences.py --check    only check: names that do not exist in the code, tests without a diagram

The checks keep the diagrams true to the application:
  - every name written like a call, name(...), must be a function or a class of app/;
  - every "control" participant must be a module of app/ (services, api, scheduler);
  - every "entity" participant must be a table of app/models;
  - every test of System › Control room (what is new, pages, by itself, Yasmine) must be covered by a diagram,
    so a delivery that adds a test also adds its sequence diagram.
"""
from __future__ import annotations

import ast
import glob
import os
import re
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
# The project whose app/ the diagrams are checked against: this one, or another copy (SEQ_PROJECT, as the tests set it).
ROOT = os.environ.get("SEQ_PROJECT") or os.path.abspath(os.path.join(HERE, "..", ".."))
APP = os.path.join(ROOT, "app")
sys.path.insert(0, HERE)
sys.path.insert(1, ROOT)

import seqdraw as sd  # noqa: E402

PACKAGES = {
    1: "Registrations & payments",
    2: "Programs, classes & professors",
    3: "Learning follow-up & analysis",
    4: "Communication & AI assistant",
    5: "Administration, website & market",
    6: "Interactions between packages",
}
NOTATION = ("Notation: actor = person; boundary = page or screen; control = part of the application (module); entity = table; "
            "box = outside service. Solid arrow, filled head: call that waits. Open head: sent without waiting. "
            "Dashed: answer. Bar: active. alt / opt / loop: fragments (alternatives, optional, repeated).")


# ------------------------------------------------------------------
# What the application holds (for the checks)
# ------------------------------------------------------------------

def code_names():
    functions, modules, tables = set(), set(), set()
    for path in glob.glob(os.path.join(APP, "**", "*.py"), recursive=True):
        rel = os.path.relpath(path, APP).replace(os.sep, "/")
        modules.add(os.path.splitext(os.path.basename(rel))[0])
        try:
            tree = ast.parse(open(path, encoding="utf-8").read())
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                functions.add(node.name)
            if isinstance(node, ast.ClassDef) and ("/models/" in "/" + rel or any(
                    isinstance(item, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__tablename__" for t in item.targets)
                    for item in node.body)):
                tables.add(node.name)          # a table: in app/models, or a class with its own __tablename__ elsewhere
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__tablename__" for t in node.targets):
                if isinstance(node.value, ast.Constant):
                    tables.add(str(node.value.value))
    return functions, modules, tables


def control_tests():
    """Every test of the Control room: key -> title (English)."""
    from app.services import abilities, guides, test_book

    tests = {}
    for group in test_book.NEWS:
        for item in group["items"]:
            tests[item["key"]] = "What's new: " + item["title"]["en"]
    for url in test_book.PAGES:
        page = guides._PAGES.get(url)
        tests[f"page:{url}"] = f"Page: {page['title'] if page else url.strip('/').replace('/', ' › ').capitalize()}"
    source = open(os.path.join(APP, "services", "automations.py"), encoding="utf-8").read()
    names = dict(re.findall(r'_item\("(\w+)",\s*"[^"]*",\s*"\w+",\s*"([^"]+)"', source))
    for key in test_book.AUTO:
        tests[f"auto:{key}"] = "By itself: " + names.get(key, key)
    for item in abilities.ABILITIES:
        card = abilities._card(item, "en")
        tests[f"yasmine:{card['key']}"] = "Yasmine: " + card["title"]
    return tests


# ------------------------------------------------------------------
# The diagrams
# ------------------------------------------------------------------

def sources():
    found = []
    for path in sorted(glob.glob(os.path.join(HERE, "src", "*", "*.puml"))):
        folder = os.path.basename(os.path.dirname(path))
        name = os.path.splitext(os.path.basename(path))[0]
        m = re.match(r"(\d+)_(\d+)_", name)
        if not m:
            continue
        package, number = int(m.group(1)), int(m.group(2))
        diagram = sd.parse(open(path, encoding="utf-8").read())
        covers = [c.strip() for c in diagram.meta.get("covers", "").split(",") if c.strip()]
        found.append({"path": path, "folder": folder, "name": name, "package": package, "number": f"{package}.{number}",
                      "diagram": diagram, "covers": covers})
    return found


CALL = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\(")
SKIP_CALLS = {"e", "i", "s", "or", "and"}


def check(found, tests):
    functions, modules, tables = code_names()
    problems = []
    for item in found:
        d, where = item["diagram"], os.path.relpath(item["path"], HERE)
        for part in d.parts:
            words = [w for w in re.split(r"[\s,]+", part["label"]) if w]
            if part["kind"] == "control":
                for w in words:
                    if re.fullmatch(r"[a-z_]+", w) and w not in modules:
                        problems.append(f"{where}: control '{w}' is not a module of app/")
            if part["kind"] == "entity":
                for w in words:
                    if re.fullmatch(r"[A-Za-z_]+", w) and w not in tables:
                        problems.append(f"{where}: entity '{w}' is not a table of app/models")
        texts = [e[5] for page in d.pages for e in page if e[0] == "msg"] + [e[1] for page in d.pages for e in page if e[0] == "return"]
        texts += [e[3] for page in d.pages for e in page if e[0] == "note"]
        for text in texts:
            for name in CALL.findall(text):
                if name not in functions and name not in SKIP_CALLS:
                    problems.append(f"{where}: {name}() is not a function of app/")
        for key in item["covers"]:
            if key not in tests:
                problems.append(f"{where}: covers '{key}', which is not a test of the Control room")
        if not d.title:
            problems.append(f"{where}: no title")
    covered = {key for item in found for key in item["covers"]}
    missing = [key for key in tests if key not in covered]
    return problems, missing


# ------------------------------------------------------------------
# Pages
# ------------------------------------------------------------------

def header_for(item, tests, page, pages):
    d = item["diagram"]
    title = f"Sequence diagram {item['number']} - {d.title}" + (f" ({page + 1}/{pages})" if pages > 1 else "")
    lines = []
    if d.meta.get("scenario"):
        lines.append(("Scenario: " + d.meta["scenario"], 7.3, sd.TXT))
    if item["covers"]:
        names = [tests.get(k, k) for k in item["covers"]]
        lines.append(("Control room tests: " + " · ".join(names), 6.3, sd.MUTED))
    return {"left": "9antra · UML sequence diagrams",
            "right": f"Package {item['package']}/6 · {PACKAGES.get(item['package'], '')}",
            "title": title, "lines": lines}


def list_page(title: str, intro: str, rows: list[tuple[str, str, str]], heads: tuple[str, str, str], widths: tuple[float, float, float],
              page_no: str):
    """A plain A4 page with a table of three columns."""
    sheet = sd.Sheet(False)
    y = sheet.header("9antra · UML sequence diagrams", "", title, [(intro, 7.3, sd.TXT)])
    x0 = sd.MARGIN + 1
    xs = [x0, x0 + widths[0], x0 + widths[0] + widths[1]]
    size = 7.2
    lh = size * sd.PT * 1.3
    for x, head in zip(xs, heads):
        sheet.text(x, y, head, size, sd.PUR, bold=True)
    y += lh + 0.6
    sheet.line([sd.MARGIN, sheet.W - sd.MARGIN], [y - lh / 2, y - lh / 2], sd.GREY, 0.5)
    for a, b, c in rows:
        if a.startswith("§"):
            y += 1.2
            sheet.text(x0, y + 0.4, a[1:], size + 0.6, sd.TXT, bold=True)
            y += lh + 1.4
            continue
        cols = [sd.wrap(a, widths[0] - 2, size), sd.wrap(b, widths[1] - 2, size), sd.wrap(c, widths[2] - 2, size)]
        for k, rows_ in enumerate(cols):
            for j, row in enumerate(rows_):
                sheet.text(xs[k] , y + j * lh, row, size, sd.TXT)
        y += max(len(c) for c in cols) * lh + 0.9
    sheet.footer(NOTATION, page_no)
    return sheet


def chunks(rows, size):
    out, cur, n = [], [], 0
    for row in rows:
        h = 2 if row[0].startswith("§") else 1 + max(len(row[1]) // 70, len(row[2]) // 45)
        if n + h > size and cur:
            out.append(cur)
            cur, n = [], 0
        cur.append(row)
        n += h
    if cur:
        out.append(cur)
    return out


def write_plantuml(found, out):
    """The code to paste in PlantUML (plantuml.com, the VS Code extension, IntelliJ): each diagram on its own, with the
    look built in (no !include), its number in the title; and every diagram in one file."""
    style = open(os.path.join(HERE, "src", "_style.iuml"), encoding="utf-8").read()
    style = "\n".join(line for line in style.splitlines() if not line.startswith("'")).strip()
    folder = os.path.join(out, "plantuml")
    every = []
    for item in found:
        text = open(item["path"], encoding="utf-8").read()
        text = re.sub(r"^!include\s+\S*_style\.iuml\s*$", style, text, flags=re.M)
        text = re.sub(r"^title (.*)$", lambda m: f"title {item['number']} - {m.group(1)}", text, count=1, flags=re.M)
        os.makedirs(os.path.join(folder, item["folder"]), exist_ok=True)
        with open(os.path.join(folder, item["folder"], item["name"] + ".puml"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        every.append(f"' ===== Sequence diagram {item['number']} =====\n{text.strip()}\n")
    with open(os.path.join(folder, "all_sequence_diagrams.puml"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("' Every 9antra sequence diagram, one after the other: PlantUML draws each @startuml ... @enduml\n"
                     "' as its own picture. On plantuml.com, paste one diagram at a time.\n\n" + "\n".join(every))


def main():
    only_check = "--check" in sys.argv
    found = sources()
    tests = control_tests()
    problems, missing = check(found, tests)
    for line in problems:
        print("CHECK", line)
    for key in missing:
        print("NO DIAGRAM", key, "-", tests[key])
    print(f"{len(found)} diagrams, {len(tests)} tests, {len(tests) - len(missing)} covered, {len(problems)} problems")
    if only_check:
        return 1 if problems or missing else 0

    out = os.path.join(HERE, "out")
    os.makedirs(out, exist_ok=True)
    import shutil
    for drawn in ("png", "svg", "plantuml"):   # made again from nothing: no page of a diagram split, renamed or removed stays
        shutil.rmtree(os.path.join(out, drawn), ignore_errors=True)
    write_plantuml(found, out)
    from matplotlib.backends.backend_pdf import PdfPages

    pages_of = {item["name"]: len(item["diagram"].pages) for item in found}
    # Index rows, then page numbers: index pages and coverage pages are counted first.
    index_rows, last = [], None
    for item in found:
        if item["package"] != last:
            index_rows.append((f"§Package {item['package']} · {PACKAGES.get(item['package'], '')}", "", ""))
            last = item["package"]
        index_rows.append((item["number"], item["diagram"].title, ""))
    index_pages = chunks(index_rows, 52)
    by_test = {}
    for item in found:
        for key in item["covers"]:
            by_test.setdefault(key, []).append(item["number"])
    cover_rows = [(key, tests[key], ", ".join(by_test.get(key, [])) or "—") for key in tests]
    cover_pages = chunks(cover_rows, 57)
    first = len(index_pages) + 1
    page_no, start = first, {}
    for item in found:
        start[item["name"]] = page_no
        page_no += pages_of[item["name"]]
    total = page_no - 1 + len(cover_pages)
    index_rows = [(a, b, "" if a.startswith("§") else f"page {start[next(i['name'] for i in found if i['number'] == a)]}") for a, b, _c in index_rows]
    index_pages = chunks(index_rows, 52)

    pdf_path = os.path.join(out, "9antra_sequence_diagrams_A4.pdf")
    with PdfPages(pdf_path) as pdf:
        n = 1
        for k, rows in enumerate(index_pages):
            sheet = list_page("UML sequence diagrams - Index" + (f" ({k + 1}/{len(index_pages)})" if len(index_pages) > 1 else ""),
                              f"{len(found)} scenarios of the 9antra application, by package (the packages of the class diagrams), "
                              f"each on its own A4 page. Drawn on {date.today():%d/%m/%Y} from diagram_kit/sequences/src.",
                              rows, ("No.", "Scenario", "Page"), (16, 150, 20), f"page {n} / {total}")
            os.makedirs(os.path.join(out, "png"), exist_ok=True)
            sheet.save(os.path.join(out, "png", f"0_index_{k + 1}.png"), None, pdf)
            n += 1
        for item in found:
            d = item["diagram"]
            folder_png = os.path.join(out, "png", item["folder"])
            folder_svg = os.path.join(out, "svg", item["folder"])
            os.makedirs(folder_png, exist_ok=True)
            os.makedirs(folder_svg, exist_ok=True)
            number = 1
            for p in range(len(d.pages)):
                suffix = f"_{p + 1}" if len(d.pages) > 1 else ""
                sheet, size, number = sd.draw_page(d, p, header_for(item, tests, p, len(d.pages)),
                                                   {"left": NOTATION, "right": f"page {n} / {total}"}, number)
                sheet.save(os.path.join(folder_png, item["name"] + suffix + ".png"), os.path.join(folder_svg, item["name"] + suffix + ".svg"), pdf)
                print(f"  {item['number']:>5}  {size:4.1f} pt  {item['name']}{suffix}")
                n += 1
        for k, rows in enumerate(cover_pages):
            sheet = list_page("Which diagram covers each Control room test" + (f" ({k + 1}/{len(cover_pages)})" if len(cover_pages) > 1 else ""),
                              "Every test of System › Control room (what is new, every page, what runs by itself, Yasmine) "
                              "and the sequence diagrams that show it.",
                              rows, ("Test", "What it tests", "Diagrams"), (46, 112, 28), f"page {n} / {total}")
            sheet.save(os.path.join(out, "png", f"9_coverage_{k + 1}.png"), None, pdf)
            n += 1
    print("written:", pdf_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
