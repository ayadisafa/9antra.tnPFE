"""Page 7: the tables a service keeps itself (defined in app/services, not app/models), drawn like the other pages."""
import ast
import glob
import os
import re

from pkgdraw import *  # noqa: F401,F403
from pkgdraw import TM, Page, classes

SERVICES = os.environ.get("SERVICES_DIR", os.path.join("..", "app", "services"))
refers = {}
for f in sorted(glob.glob(os.path.join(SERVICES, "*.py"))):
    for c in ast.parse(open(f, encoding="utf-8").read()).body:
        if not isinstance(c, ast.ClassDef) or not any(isinstance(s, ast.Assign) and getattr(s.targets[0], "id", "") == "__tablename__"
                                                      for s in c.body):
            continue
        cols, links = [], []
        for s in c.body:
            if isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name) and "Column(" in ast.unparse(s.value):
                name, first = s.targets[0].id, ast.unparse(s.value).split("Column(", 1)[1]
                m = re.match(r"\s*(\w+)", first)
                cols.append((name, TM.get(m.group(1), m.group(1)) if m else "String"))
                if name.endswith("_id") and name != "id":
                    links.append(name[:-3])
        classes[c.name] = cols
        refers[c.name] = links

GROUPS = [("Professors and classes", ["ClassTake", "TeachRequest", "SessionReplacement", "ProfessorAnnouncement", "ClassDeparture"]),
          ("Sessions and candidates", ["SessionCheck", "SessionReminderSent", "CourseRequest"]),
          ("Programs and messages", ["ProgramSetup", "PlannedResend", "PushSubscription", "SentMessage"])]
GROUPS = [(title, [name for name in names if name in classes]) for title, names in GROUPS]

p = Page("Class diagram (7/7) - Tables kept by the services", "Tables kept by the services (app/services)", k=6, bw=27.5, fs=5.2)
inner_w, bottoms = 92 / len(GROUPS), []
for i, (title, members) in enumerate(GROUPS):
    x0 = 4 + i * inner_w
    x1 = x0 + inner_w - 1
    y = 18.0
    for name in members:
        p.cls(name, (x0 + x1) / 2, y)
        y += p.height(name) + 5.2
    p.subpkg(x0, 12.2, x1, max(y - 3.2, 40), title)
    bottoms.append(max(y - 3.2, 40))
p.pkg(3, 7, 97, max(bottoms) + 1.5)
import textwrap  # noqa: E402

shortest = min(range(len(GROUPS)), key=lambda index: bottoms[index])
x_text, y_text = 4 + shortest * inner_w + 1.5, bottoms[shortest] + 5.0
p.ax.text(x_text, y_text, "Their links to the classes of pages 1 to 5", fontsize=6.0, fontweight="bold", color="#374151", va="top")
y_text += 2.8
for name in [name for _t, names in GROUPS for name in names if refers.get(name)]:
    for k, line in enumerate(textwrap.wrap(f"{name} → {', '.join(refers[name])}", 46)):
        p.ax.text(x_text + (2.0 if k else 0), y_text, line, fontsize=5.3, color="#4B5563", va="top")
        y_text += 2.2
    y_text += 0.4
p.note("Each table is defined in the service that uses it (for example services/class_takes.py). Each class shows its main attributes.")
p.save("class_7_service_tables")
print("ok")
