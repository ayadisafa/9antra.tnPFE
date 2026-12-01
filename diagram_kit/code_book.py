"""Every diagram with its PlantUML code: one A4 PDF where each diagram page is followed by the code that draws it in
PlantUML (monospace, numbered lines), and every .puml gathered in plantuml_all/, in the order of the report.

    python code_book.py      (after make_everything.py)  -> 9antra_UML_with_PlantUML_A4.pdf, plantuml_all/
"""
import glob
import io
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "sequences"))

import seqdraw as sd  # noqa: E402

KEYWORDS = re.compile(r"^\s*(@startuml|@enduml|title|actor|boundary|control|entity|database|participant|collections|queue|usecase|rectangle|"
                      r"package|class|enum|node|artifact|component|folder|cloud|alt|else|opt|loop|par|break|critical|group|end|note|ref|"
                      r"autonumber|newpage|activate|deactivate|return|skinparam|hide|left to right|==|\.\.\.)\b")
MONO, SIZE = "Consolas", 6.7


def entries():
    """(part, title, code file, PDF file, its pages) in the order of the report."""
    from pypdf import PdfReader

    found = []
    arch = os.path.join(HERE, "architecture")
    found.append(("Architecture", "Physical architecture", os.path.join(arch, "physical.puml"), os.path.join(arch, "out", "9antra_architecture_A4.pdf"), [0]))
    found.append(("Architecture", "Logical architecture", os.path.join(arch, "logical.puml"), os.path.join(arch, "out", "9antra_architecture_A4.pdf"), [1]))
    uses = sorted(glob.glob(os.path.join(HERE, "usecases", "src", "*.puml")))
    for index, path in enumerate(uses):
        title = re.search(r"^title (.*)$", open(path, encoding="utf-8").read(), re.M)
        found.append(("Use cases", title.group(1) if title else os.path.basename(path), path,
                      os.path.join(HERE, "usecases", "out", "9antra_use_cases_A4.pdf"), [index]))
    for number in range(1, 8):
        code = glob.glob(os.path.join(HERE, "plantuml_class", f"class_{number}_*.puml"))
        page = glob.glob(os.path.join(HERE, "pk", f"class_{number}_*.pdf"))
        if code and page:
            title = re.search(r"^title (.*)$", open(code[0], encoding="utf-8").read(), re.M)
            found.append(("Classes", title.group(1) if title else f"Class diagram {number}", code[0], page[0], [0]))
    sequences = os.path.join(HERE, "sequences", "out", "9antra_sequence_diagrams_A4.pdf")
    reader = PdfReader(sequences)
    pages_of = {}
    for index, page in enumerate(reader.pages):
        m = re.search(r"Sequence diagram (\d+\.\d+) -", page.extract_text() or "")
        if m:
            pages_of.setdefault(m.group(1), []).append(index)
    for path in sorted(glob.glob(os.path.join(HERE, "sequences", "out", "plantuml", "*", "*.puml"))):
        name = os.path.splitext(os.path.basename(path))[0]
        m = re.match(r"(\d+)_(\d+)_", name)
        number = f"{int(m.group(1))}.{int(m.group(2))}"
        title = re.search(r"^title (.*)$", open(path, encoding="utf-8").read(), re.M)
        found.append(("Sequences", f"Sequence diagram {title.group(1) if title else number}", path, sequences, pages_of.get(number, [])))
    return found


def _wrap(line: str, width: int) -> list[str]:
    rows = []
    while len(line) > width:
        cut = line.rfind(" ", 0, width)
        cut = cut if cut > width // 2 else width
        rows.append(line[:cut])
        line = "    " + line[cut:].lstrip()
    return rows + [line]


def code_pages(part: str, title: str, path: str) -> list:
    """The code on as many A4 pages as it needs."""
    lines = open(path, encoding="utf-8").read().rstrip("\n").split("\n")
    rows = []
    for number, line in enumerate(lines, 1):
        colour = sd.MUTED if line.strip().startswith("'") else (sd.PUR if KEYWORDS.match(line) else sd.TXT)
        for k, row in enumerate(_wrap(line.replace("\t", "  "), 128)):
            rows.append((number if k == 0 else None, row, colour))
    per_page = 84
    pages = [rows[start:start + per_page] for start in range(0, len(rows), per_page)] or [[]]
    sheets = []
    for index, chunk in enumerate(pages):
        sheet = sd.Sheet(False)
        head = f"PlantUML code · {title}" + (f" ({index + 1}/{len(pages)})" if len(pages) > 1 else "")
        top = sheet.header("9antra · PlantUML code", part, head,
                           [(os.path.relpath(path, HERE).replace(os.sep, "/") + " · paste it in plantuml.com, or open it with the "
                             "PlantUML extension of VS Code (Alt+D)", 6.6, sd.MUTED)])
        lh = SIZE * sd.PT * 1.27
        height = len(chunk) * lh + 4
        sheet.ax.add_patch(sd.FancyBboxPatch((sd.MARGIN, top - 1), sheet.W - 2 * sd.MARGIN, height, boxstyle="round,pad=0,rounding_size=1.5",
                                             fc="#F8F7FC", ec="#E4E1EE", lw=0.6, zorder=1))
        y = top + 1.8
        for number, row, colour in chunk:
            if number is not None:
                sheet.ax.text(sd.MARGIN + 7.5, y, str(number), fontsize=SIZE - 0.6, family=MONO, color=sd.GREY, ha="right", va="center", zorder=3)
            sheet.ax.text(sd.MARGIN + 9.5, y, row, fontsize=SIZE, family=MONO, color=colour, va="center", zorder=3)
            y += lh
        sheet.footer("The code draws the diagram on the page before. PlantUML (plantuml.com) is the standard text language of UML diagrams.",
                     f"{part}")
        sheets.append(sheet)
    return sheets


def main():
    from matplotlib.backends.backend_pdf import PdfPages
    from pypdf import PdfReader, PdfWriter

    items = entries()
    gather = os.path.join(HERE, "plantuml_all")
    shutil.rmtree(gather, ignore_errors=True)
    folders = {"Architecture": "1_architecture", "Use cases": "2_use_cases", "Classes": "3_classes", "Sequences": "4_sequences"}
    index_lines = ["9antra - the PlantUML code of every diagram, in the order of the report (9antra_UML_with_PlantUML_A4.pdf).",
                   "Paste a file in plantuml.com, or open it in VS Code with the PlantUML extension (Alt+D).", ""]
    writer = PdfWriter()
    readers = {}
    counters = {}
    for part, title, path, pdf, pages in items:
        counters[part] = counters.get(part, 0) + 1
        target = os.path.join(gather, folders[part], f"{counters[part]:02d}_{os.path.basename(path)}")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(path, target)
        index_lines.append(f"{os.path.relpath(target, gather).replace(os.sep, '/'):70} {title}")
        reader = readers.setdefault(pdf, PdfReader(pdf))
        for page in pages:
            writer.add_page(reader.pages[page])
        buffer = io.BytesIO()
        with PdfPages(buffer) as code_pdf:
            for sheet in code_pages(part, title, path):
                sheet.save(None, None, code_pdf)
        buffer.seek(0)
        for page in PdfReader(buffer).pages:
            writer.add_page(page)
        print(f"  {part:12} {title[:70]}")
    with open(os.path.join(gather, "README.txt"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(index_lines) + "\n")
    target = os.path.join(HERE, "9antra_UML_with_PlantUML_A4.pdf")
    with open(target, "wb") as handle:
        writer.write(handle)
    print(f"written: {target} ({len(writer.pages)} pages, {len(items)} diagrams with their code)")


if __name__ == "__main__":
    main()
