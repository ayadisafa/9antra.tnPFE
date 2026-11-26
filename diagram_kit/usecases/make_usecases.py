"""Draws every use case diagram of src/ on its own A4 page: out/png, out/svg, and one PDF. The .puml files themselves
are the PlantUML code (they open in PlantUML as they are).

    python make_usecases.py
"""
from __future__ import annotations

import glob
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import usedraw  # noqa: E402
from usedraw import sd  # noqa: E402

NOTATION = ("Notation: stick figure = actor (a person, the scheduler, an outside service); oval = use case; the rectangle = "
            "the part of the application. Line: the actor takes part. Dashed arrow: «include» (always done with it) or "
            "«extend» (done with it in some cases). Hollow triangle: an actor is a kind of another.")


def main():
    from matplotlib.backends.backend_pdf import PdfPages

    out = os.path.join(HERE, "out")
    for folder in ("png", "svg"):
        shutil.rmtree(os.path.join(out, folder), ignore_errors=True)
        os.makedirs(os.path.join(out, folder), exist_ok=True)
    sources = sorted(glob.glob(os.path.join(HERE, "src", "*.puml")))
    with PdfPages(os.path.join(out, "9antra_use_cases_A4.pdf")) as pdf:
        for number, path in enumerate(sources, 1):
            name = os.path.splitext(os.path.basename(path))[0]
            d = usedraw.parse(open(path, encoding="utf-8").read())
            lines = [("Scenario: " + d["meta"]["scenario"], 7.3, sd.TXT)] if d["meta"].get("scenario") else []
            sheet, size = usedraw.draw(d, {"left": "9antra · UML use case diagrams", "right": f"{len(d['cases'])} use cases",
                                           "title": d["title"], "lines": lines},
                                       {"left": NOTATION, "right": f"page {number} / {len(sources)}"})
            sheet.save(os.path.join(out, "png", name + ".png"), os.path.join(out, "svg", name + ".svg"), pdf)
            print(f"  {size:4.1f} pt  {name}")
    print("written:", os.path.join(out, "9antra_use_cases_A4.pdf"))


if __name__ == "__main__":
    main()
