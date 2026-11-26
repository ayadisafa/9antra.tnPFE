"""Draws the 6 class diagram pages into the folder pk/ (PNG, SVG and PDF)."""
import runpy
for script in ["p1.py", "p2.py", "p345.py", "draw2.py", "p7.py"]:
    print("drawing", script)
    runpy.run_path(script, run_name="__main__")
print("done: see the pk folder")
