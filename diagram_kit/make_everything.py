"""Every diagram of 9antra, drawn again from the code and put in one A4 PDF, in the order of a report:

    1. architecture  (architecture/)  physical (deployment) and logical (layers) — A4 landscape
    2. use cases     (usecases/)      an overview, then one diagram per package
    3. classes       (pk/, made by make_all.py)  7 pages, plus their PlantUML code (plantuml_class/)
    4. sequences     (sequences/)     one scenario per page, with its index and the Control room table

    python make_everything.py         -> 9antra_UML_A4.pdf (each part also keeps its own PNG, SVG, PDF and PlantUML code)
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STEPS = [("architecture", ["arch_draw.py"]), ("usecases", ["make_usecases.py"]), ("", ["make_all.py", "class_puml.py"]),
         ("sequences", ["make_sequences.py"])]


def run(folder: str, script: str) -> None:
    print(f"== {os.path.join(folder, script)}", flush=True)
    done = subprocess.run([sys.executable, script], cwd=os.path.join(HERE, folder), env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if done.returncode not in (0,):
        raise SystemExit(f"{script} failed ({done.returncode})")


def main():
    for folder, scripts in STEPS:
        for script in scripts:
            run(folder, script)
    from pypdf import PdfWriter

    parts = [os.path.join(HERE, "architecture", "out", "9antra_architecture_A4.pdf"),
             os.path.join(HERE, "usecases", "out", "9antra_use_cases_A4.pdf")]
    parts += [os.path.join(HERE, "pk", name) for name in sorted(os.listdir(os.path.join(HERE, "pk"))) if name.endswith(".pdf")]
    parts.append(os.path.join(HERE, "sequences", "out", "9antra_sequence_diagrams_A4.pdf"))
    writer = PdfWriter()
    for part in parts:
        writer.append(part)
    target = os.path.join(HERE, "9antra_UML_A4.pdf")
    with open(target, "wb") as handle:
        writer.write(handle)
    print(f"written: {target} ({len(writer.pages)} pages)")
    run("", "code_book.py")              # each diagram followed by its PlantUML code, and plantuml_all/


if __name__ == "__main__":
    main()
