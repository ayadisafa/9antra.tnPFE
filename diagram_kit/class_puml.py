"""Writes the PlantUML code of the class diagrams, read from the code itself (app/models, and the tables the services
keep), grouped in the same packages as the pages drawn by make_all.py (p1, p2, p345, p7).

    python class_puml.py          -> plantuml_class/class_<n>_<package>.puml and class_all.puml

Every attribute is written (the drawn pages show the main ones), and every link a foreign key makes ("1" to "0..*").
"""
import ast
import glob
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "..", "app")
OUT = os.path.join(HERE, "plantuml_class")
TM = {"Numeric": "Decimal", "LargeBinary": "Binary", "ForeignKey": "String", "SQLEnum": "Enum"}


def read(paths, tables_only):
    found, enums = {}, {}
    for path in paths:
        for node in ast.parse(open(path, encoding="utf-8").read()).body:
            if not isinstance(node, ast.ClassDef):
                continue
            if any("Enum" in ast.unparse(base) for base in node.bases):
                enums[node.name] = [s.targets[0].id for s in node.body if isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name)
                                    and s.targets[0].id.isupper()]
                continue
            table = next((s.value.value for s in node.body if isinstance(s, ast.Assign) and getattr(s.targets[0], "id", "") == "__tablename__"
                          and isinstance(s.value, ast.Constant)), None)
            if tables_only and table is None:
                continue
            cols = []
            for s in node.body:
                if isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name) and "Column(" in ast.unparse(s.value):
                    source = ast.unparse(s.value)
                    first = source.split("Column(", 1)[1]
                    m = re.match(r"\s*(\w+)", first)
                    kind = m.group(1) if m else "String"
                    if kind in ("SQLEnum", "Enum"):
                        e = re.search(r"Enum\((\w+)", first)
                        kind = e.group(1) if e else "Enum"
                    fk = re.search(r"ForeignKey\(\s*['\"](\w+)\.", source)
                    cols.append((s.targets[0].id, TM.get(kind, kind), fk.group(1) if fk else None))
            seen, unique = set(), []
            for col in cols:                      # a column written twice in a class counts once
                if col[0] not in seen:
                    seen.add(col[0])
                    unique.append(col)
            if unique:
                found[node.name] = {"table": table, "cols": unique}
    return found, enums


def _camel(words: str) -> str:
    return "".join(part.capitalize() for part in words.split("_"))


def target_of(col: str, fk_table: str | None, by_table: dict, every: dict) -> str | None:
    """The class a column points to: its foreign key, else (the services' tables keep plain identifiers) its name:
    professor_id, absent_professor_id -> Professor; class_group_id -> ClassGroup; session_id -> ClassSession."""
    if fk_table:
        return by_table.get(fk_table)
    if not col.endswith("_id") or col == "id":
        return None
    stem = col[:-3]
    special = {"session": "ClassSession", "thread": "EmailThread", "class_session": "ClassSession", "user": "User"}
    if stem in special and special[stem] in every:
        return special[stem]
    parts = stem.split("_")
    for start in range(len(parts)):
        name = _camel("_".join(parts[start:]))
        if name in every:
            return name
    return None


def packages():
    """The packages of the drawn pages, read from their scripts."""
    def names(text):
        return re.findall(r'"([A-Z]\w+)"', text)

    found = [("Registrations & payments", names(open(os.path.join(HERE, "p1.py"), encoding="utf-8").read().split("p.pkg", 1)[1])),
             ("Programs, classes & professors", names(open(os.path.join(HERE, "p2.py"), encoding="utf-8").read().split("R = [", 1)[1].split("]]", 1)[0]))]
    source = open(os.path.join(HERE, "p345.py"), encoding="utf-8").read()
    for chunk in source.split("column_page(\"")[1:]:
        title = re.search(r'"Class diagram \(\d/\d\) - Package \\"([^"\\]+)\\""', chunk)
        groups = chunk.split("[(", 1)[1].split("k=", 1)[0]
        found.append((title.group(1) if title else "Package", names(groups)))
    page7 = open(os.path.join(HERE, "p7.py"), encoding="utf-8").read().split("GROUPS = [", 1)[1].split("GROUPS = [(", 1)[0]
    found.append(("Tables kept by the services", [name for name in names(page7) if name not in ("Professors", "Sessions", "Programs")]))
    return found


def main():
    models, enums = read(sorted(glob.glob(os.path.join(APP, "models", "*.py"))), False)
    services, more_enums = read(sorted(glob.glob(os.path.join(APP, "services", "*.py"))), True)
    enums.update({name: values for name, values in more_enums.items() if name in ("ClassStatus",) or name not in enums})
    enums.setdefault("ClassStatus", ["NOT_STARTED", "ONGOING", "COMPLETED"])
    every = {**models, **services}
    by_table = {info["table"]: name for name, info in every.items() if info["table"]}
    groups = packages()
    os.makedirs(OUT, exist_ok=True)
    whole = ["@startuml", "skinparam classAttributeIconSize 0", "skinparam shadowing false", "hide methods", "hide empty members",
             "title 9antra - every class", ""]
    links_all = []
    pages = [1, 2, 3, 4, 5, 7]                   # the numbers of the drawn pages (page 6 shows the packages' links)
    for number, (title, members) in zip(pages, groups):
        members = list(dict.fromkeys(name for name in members if name in every or name in enums))
        lines = ["@startuml", "skinparam classAttributeIconSize 0", "skinparam shadowing false", "hide methods", "hide empty members",
                 f'title Class diagram ({number}/7) - Package "{title}"', "", f'package "{title}" {{']
        whole.append(f'package "{title}" {{')
        for name in members:
            block = ([f"  enum {name} {{"] + [f"    {value}" for value in enums[name]] + ["  }"]) if name in enums and name not in every else (
                [f"  class {name} {{"] + [f"    - {col} : {kind}" for col, kind, _fk in every[name]["cols"]] + ["  }"])
            lines += block
            whole += block
        lines.append("}")
        whole.append("}")
        outside, links = set(), []
        for name in members:
            if name not in every:
                continue
            for col, kind, fk in every[name]["cols"]:
                if kind in enums:
                    links.append(f"{name} ..> {kind}")
                    if kind not in members:
                        outside.add(kind)
                target = target_of(col, fk, by_table, every)
                if target and target != name:
                    links.append(f'{target} "1" -- "0..*" {name} : {col}')
                    if target not in members:
                        outside.add(target)
        for name in sorted(outside):
            lines.append(f"{'enum' if name in enums and name not in every else 'class'} {name} <<other package>>")
        lines += [""] + sorted(set(links)) + ["@enduml", ""]
        links_all += links
        slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
        with open(os.path.join(OUT, f"class_{number}_{slug}.puml"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(lines))
        print(f"  class_{number}_{slug}.puml: {len(members)} classes, {len(set(links))} links")
    # Page 6: the packages and how many links go from one to another (the drawn page 6, draw2.py).
    home = {}
    for index, (title, members) in enumerate(groups[:5]):
        for name in members:
            home.setdefault(name, index)
    between = {}
    for name, info in every.items():
        for col, kind, fk in info["cols"]:
            target = target_of(col, fk, by_table, every)
            if target and name in home and target in home and home[name] != home[target]:
                key = (home[name], home[target])
                between[key] = between.get(key, 0) + 1
    six = ["@startuml", "skinparam shadowing false", "skinparam packageStyle rectangle", "hide members", "hide circle",
           'title Class diagram (6/7) - Interactions between packages', ""]
    for index, (title, members) in enumerate(groups[:5]):
        six.append(f'package "{title}" as P{index + 1} {{')
        six += [f"  class {name}" for name in dict.fromkeys(members) if name in every]
        six.append("}")
    six.append("")
    six += [f"P{a + 1} ..> P{b + 1} : {count} link{'s' if count > 1 else ''}" for (a, b), count in sorted(between.items())]
    six += ["@enduml", ""]
    with open(os.path.join(OUT, "class_6_interactions_between_packages.puml"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(six))
    print(f"  class_6_interactions_between_packages.puml: {len(between)} package links")
    placed = {name for _t, members in groups for name in members}
    rest = sorted(name for name in every if name not in placed)
    if rest:
        whole.append('package "Other tables" {')
        whole += [line for name in rest for line in [f"  class {name} {{"] + [f"    - {c} : {k}" for c, k, _f in every[name]["cols"]] + ["  }"]]
        whole.append("}")
    whole += [""] + sorted(set(links_all)) + ["@enduml", ""]
    with open(os.path.join(OUT, "class_all.puml"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(whole))
    print(f"  class_all.puml: {len(every)} classes ({len(rest)} outside the pages: {', '.join(rest)})")


if __name__ == "__main__":
    main()
