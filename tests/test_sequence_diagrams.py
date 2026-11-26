"""The UML sequence diagrams (diagram_kit/sequences) stay true to the application.

A change of the application that removes or renames a function a diagram shows, a module or a table, or that adds a
test to the Control room with no diagram, fails here until the diagram is updated. The pictures must also have been
drawn again after their text changed (python diagram_kit/sequences/make_sequences.py).

The diagrams are read from this project's diagram_kit (DIAGRAMS_FOLDER can say otherwise) and checked against the
code of the application being tested (APP_FOLDER: the staging copy before a deploy).
"""
import glob
import os
import subprocess
import sys

import testenv

check = testenv.Checks()

folder = os.environ.get("DIAGRAMS_FOLDER") or next(
    (path for path in (os.path.join(testenv.PROJECT, "diagram_kit", "sequences"),
                       os.path.join(os.path.dirname(testenv.TESTS), "diagram_kit", "sequences"),
                       r"D:\Work\9antra\diagram_kit\sequences") if os.path.isfile(os.path.join(path, "make_sequences.py"))),
    None)
check("the sequence diagrams are found", folder is not None, "no diagram_kit/sequences/make_sequences.py")
if folder is None:
    check.done()

done = subprocess.run([sys.executable, "make_sequences.py", "--check"], cwd=folder, capture_output=True, text=True,
                      encoding="utf-8", errors="replace", timeout=600,
                      env=dict(os.environ, PYTHONIOENCODING="utf-8", SEQ_PROJECT=testenv.PROJECT))
output = done.stdout + done.stderr
lines = output.splitlines()
summary = next((line for line in lines if " diagrams, " in line and " tests, " in line), "")
check("every diagram can be read", bool(summary) and "Traceback" not in output, output[-1500:])

wrong = [line[6:] for line in lines if line.startswith("CHECK ")]
check("every name a diagram shows still exists in the application (functions, modules, tables)", not wrong,
      "\n      " + "\n      ".join(wrong[:15]))

missing = [line[11:] for line in lines if line.startswith("NO DIAGRAM ")]
check("every test of the Control room has its sequence diagram", not missing,
      "\n      " + "\n      ".join(missing[:15]))

stale = []
for source in glob.glob(os.path.join(folder, "src", "*", "*.puml")):
    package, name = os.path.basename(os.path.dirname(source)), os.path.splitext(os.path.basename(source))[0]
    pictures = glob.glob(os.path.join(folder, "out", "png", package, name + ".png")) + \
        glob.glob(os.path.join(folder, "out", "png", package, name + "_[0-9].png"))
    if not pictures or min(os.path.getmtime(p) for p in pictures) < os.path.getmtime(source):
        stale.append(f"{package}/{name}")
check("every diagram's A4 pages were drawn after its last change", not stale,
      "run make_sequences.py again: " + ", ".join(stale[:10]))

print(summary)
check.done()
