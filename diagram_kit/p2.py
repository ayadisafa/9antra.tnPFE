from pkgdraw import *
p = Page("Class diagram (2/6) - Package \"Programs, classes & professors\"", "Programs, classes & professors", k=5, bw=25)
p.pkg(3, 7, 97, 137)
X = [18.5, 50.5, 82.5]
R = [["ProgramFile", "Program", "ProgramProposal"],
     ["ProgramLevel", "ClassGroup", "CourseBatch"],
     ["WeeklyCurriculum", "ClassSession", "BatchSession"],
     ["CurriculumResource", "ClassStatus", "Professor"],
     ["Skill", "ProfessorAvailability", "ProfessorAbsence"]]
tops = p.rows(X, R, 13.5, 6.0)
B = p.box
def gx(a, b): return (B[a][2] + B[b][0]) / 2          # gutter between two horizontally adjacent boxes
def gy(a, b): return (B[a][3] + B[b][1]) / 2          # gutter between two vertically adjacent boxes
# Program content
a = p.P("Program", "L", 0.5); p.link([a, (B["ProgramFile"][2], a[1])], "has", ma="1", mb="0..*", comp=True)
a = p.P("Program", "R", 0.5); p.link([a, (B["ProgramProposal"][0], a[1])], "completed by", ma="1", mb="0..*")
a = p.P("Program", "L", 0.85); x = gx("ProgramLevel", "ClassGroup") - 1.5
p.link([a, (x, a[1]), (x, p.P("ProgramLevel", "R", 0.3)[1]), p.P("ProgramLevel", "R", 0.3)], "contains", ma="1", mb="1..*", comp=True, seg=1, side="left")
a = p.P("ProgramLevel", "B"); p.link([a, p.P("WeeklyCurriculum", "T")], "contains", ma="1", mb="1..*", comp=True, side="right")
a = p.P("WeeklyCurriculum", "B"); p.link([a, p.P("CurriculumResource", "T")], "has", ma="1", mb="0..*", comp=True, side="right")
# classes
a = p.P("Program", "B"); p.link([a, p.P("ClassGroup", "T")], "is taught in", ma="1", mb="0..*", side="right")
a = p.P("ClassGroup", "B", 0.35); p.link([a, p.P("ClassSession", "T", 0.35)], "schedules", ma="1", mb="0..*", comp=True, side="right")
a = p.P("ClassGroup", "R", 0.92); x = B["ClassGroup"][2] + 1.6; t = p.P("ClassStatus", "R", 0.5)
p.link([a, (x, a[1]), (x, t[1]), t], "status", dashed=True, arrow=True, seg=1, where=0.2, side="right")
a = p.P("Program", "R", 0.85); x = B["ClassGroup"][2] + 3.5
p.link([a, (x, a[1]), (x, p.P("CourseBatch", "L", 0.3)[1]), p.P("CourseBatch", "L", 0.3)], "planned in", ma="1", mb="0..*", seg=1, side="right", where=0.4)
a = p.P("CourseBatch", "B"); p.link([a, p.P("BatchSession", "T")], "contains", ma="1", mb="0..*", comp=True, side="right")
# BatchSession -> WeeklyCurriculum (below row 3)
y = tops[3] - 3.0
a = p.P("BatchSession", "B", 0.25); t = p.P("WeeklyCurriculum", "B", 0.8)
p.link([a, (a[0], y), (t[0], y), t], "covers", ma="0..*", mb="1", seg=1, where=0.2)
a = p.P("BatchSession", "B", 0.6); p.link([a, p.P("Professor", "T", 0.6)], "given by", ma="0..*", mb="1", side="right")
# professors
a = p.P("Professor", "L", 0.2); x = B["CourseBatch"][0] - 1.6; t = p.P("ClassGroup", "R", 0.45)
p.link([a, (x, a[1]), (x, t[1]), t], "teaches", ma="1", mb="0..*", seg=1, side="right", where=0.6)
a = p.P("Professor", "B", 0.5); p.link([a, p.P("ProfessorAbsence", "T", 0.5)], "declares", ma="1", mb="0..*", comp=True, side="right")
y = gy("Professor", "ProfessorAbsence") + 0.0
a = p.P("Professor", "L", 0.85); t = p.P("ProfessorAvailability", "T", 0.7)
p.link([a, (t[0], a[1]), t], "has", ma="1", mb="0..*", comp=True, seg=0)
y2 = tops[4] - 3.0
a = p.P("Professor", "L", 0.6); t = p.P("Skill", "T", 0.75); xg = gx("ClassStatus", "Professor") - 1.5
p.link([a, (xg, a[1]), (xg, y2), (t[0], y2), t], "masters", ma="0..*", mb="0..*", seg=2, where=0.3)
a = p.P("WeeklyCurriculum", "L", 0.5); xm = B["WeeklyCurriculum"][0] - 1.6; t = p.P("Skill", "L", 0.5)
p.link([a, (xm, a[1]), (xm, t[1]), t], "requires", ma="0..*", mb="0..1", seg=1, side="rot")
p.note("Each class shows its main attributes; the full list is in the appendix. Filled diamond: composition. Dashed arrow: uses an enumeration.")
p.save("class_2_programs_classes_professors")
print("ok")
