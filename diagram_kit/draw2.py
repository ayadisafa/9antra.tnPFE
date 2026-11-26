import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon
import math

W, H = 100, 141
fig = plt.figure(figsize=(8.27, 11.69))
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
BW, BH = 14.5, 4.4
PUR, FILL, GREY, TXT, LINE = "#6D28D9", "#F5F3FF", "#9CA3AF", "#1F2937", "#6B7280"
pos = {}

def pkg(title, x0, y0, x1, y1):
    ax.add_patch(FancyBboxPatch((x0, y0), x1-x0, y1-y0, boxstyle="round,pad=0,rounding_size=1.5",
                                fc="white", ec=GREY, lw=1.1, zorder=1))
    ax.text((x0+x1)/2, y0+2.3, title, ha="center", va="center", fontsize=9, fontweight="bold", color=TXT, zorder=5)

def cls(name, x, y):
    pos[name] = (x, y)
    ax.add_patch(FancyBboxPatch((x-BW/2, y-BH/2), BW, BH, boxstyle="round,pad=0,rounding_size=0.8",
                                fc=FILL, ec=PUR, lw=1.0, zorder=4))
    ax.text(x, y, name, ha="center", va="center", fontsize=7.2, color=TXT, zorder=5)

def L(x, y): return (x, y)
def T(n, dx=0): x, y = pos[n]; return (x+dx, y-BH/2)
def B(n, dx=0): x, y = pos[n]; return (x+dx, y+BH/2)
def Lf(n, dy=0): x, y = pos[n]; return (x-BW/2, y+dy)
def R(n, dy=0): x, y = pos[n]; return (x+BW/2, y+dy)

def path(pts, label=None, seg=0, where=0.5, side="above", comp=False, fs=5.6):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=LINE, lw=0.8, zorder=2, solid_joinstyle="round")
    if comp:  # filled diamond at the start point (the "whole")
        (x0, y0), (x1, y1) = pts[0], pts[1]
        a = math.atan2(y1-y0, x1-x0); s = 1.1
        p0 = (x0, y0); p1 = (x0+math.cos(a)*s+math.cos(a+math.pi/2)*s*0.55, y0+math.sin(a)*s+math.sin(a+math.pi/2)*s*0.55)
        p2 = (x0+math.cos(a)*2*s, y0+math.sin(a)*2*s); p3 = (x0+math.cos(a)*s-math.cos(a+math.pi/2)*s*0.55, y0+math.sin(a)*s-math.sin(a+math.pi/2)*s*0.55)
        ax.add_patch(Polygon([p0, p1, p2, p3], closed=True, fc="#4B5563", ec="#4B5563", zorder=6))
    if label:
        (x0, y0), (x1, y1) = pts[seg], pts[seg+1]
        mx, my = x0+(x1-x0)*where, y0+(y1-y0)*where
        if y0 == y1:   # horizontal segment: write above it
            my += -0.9 if side == "above" else 0.9
            ax.text(mx, my, label, ha="center", va="center", fontsize=fs, color="#374151", zorder=7)
        else:          # vertical segment: write beside it
            ha = "left" if side == "right" else "right"
            mx += 0.5 if side == "right" else -0.5
            ax.text(mx, my, label, ha=ha, va="center", fontsize=fs, color="#374151", zorder=7,
                    bbox=dict(boxstyle="round,pad=0.08", fc="white", ec="none"))

ax.text(W/2, 2.8, "Class diagram (6/6) - Interactions between packages", ha="center", va="center", fontsize=12.5, fontweight="bold", color=TXT)

# ---------------- packages and classes ----------------
pkg("Communication & AI assistant", 3, 6, 73, 30)
for i, n in enumerate(["EmailThread", "CandidateEmail", "ChatLine", "AgentRun"]): cls(n, 12+i*17.5, 14)
for i, n in enumerate(["TeamMessage", "ProfessorAnswer", "KnowledgeEntry", "Notification"]): cls(n, 12+i*17.5, 24)
pkg("Administration,\nwebsite & market", 77, 6, 98, 30)
cls("User", 87.5, 15.5); cls("WebsiteItem", 87.5, 24.5)

pkg("Programs, classes & professors", 3, 40, 64, 70)
cls("Professor", 13, 49); cls("Program", 33, 49); cls("WeeklyCurriculum", 53, 49)
cls("ProfessorAbsence", 13, 63); cls("ClassGroup", 33, 63); cls("ClassSession", 53, 63)
pkg("Registrations & payments", 72, 40, 98, 74)
cls("RegistrationBias", 87, 49); cls("Candidate", 87, 57.5); cls("Registration", 87, 66.5)

pkg("Learning follow-up & analysis", 3, 82, 98, 139)
colA, colC, colD = 14, 49, 88
rows = [92, 100.5, 109, 117.5, 126, 134.5]
for n, y in zip(["ClassWeek", "ClassMaterial", "WeekQuestion", "ResourceReminder"], rows): cls(n, colA, y)
for n, y in zip(["SessionRating", "Attendance", "SessionJoin", "CandidateAbsence"], rows): cls(n, colC, y)
for n, y in zip(["ProgramProgress", "Quiz", "QuizAgentMessage", "FollowupSend", "CandidateFeedback", "Certificate"], rows): cls(n, colD, y)

# ---------------- links: top packages -> middle ----------------
path([R("AgentRun"), Lf("User", dy=-1.5)], "triggers", where=0.55)
path([T("User", dx=-4), (83.5, 5.2), (47, 5.2), T("ChatLine", dx=-0.5)], "writes", seg=1, where=0.45)
path([R("User"), (96.5, 15.5), (96.5, 37.5), (15, 37.5), T("Professor", dx=2)], "is", seg=2, where=0.35)
path([B("WebsiteItem"), (87.5, 35.5), (35, 35.5), T("Program", dx=2)], "publishes", seg=1, where=0.25)
path([B("TeamMessage", dx=-3), (9, 31.5), (5, 31.5), (5, 63), Lf("ProfessorAbsence")], "gives", seg=2, where=0.72, side="right")
path([B("ProfessorAnswer"), (29.5, 33), (11, 33), T("Professor", dx=-2)], "written by", seg=1, where=0.55)
path([B("KnowledgeEntry"), (47, 34), (33, 34), T("Program", dx=0)], "about", seg=1, where=0.45)
path([B("Notification", dx=-3), (61, 36.5), (31, 36.5), T("Program", dx=-2)], "concerns", seg=1, where=0.2)
path([B("Notification", dx=0), (64, 32), (68, 32), (68, 57.5), Lf("Candidate")], "concerns", seg=3, where=0.62)
path([B("Notification", dx=3), (67, 31), (70, 31), (70, 61.5), (89, 61.5), T("Registration", dx=2)], "concerns", seg=3, where=0.22, side="below")
path([R("EmailThread", dy=1), (20.5, 15), (20.5, 30.5), (66.5, 30.5), (66.5, 56.5), Lf("Candidate", dy=-1)], "written by", seg=2, where=0.45)
path([R("CandidateEmail", dy=1), (38, 15), (38, 29.2), (69, 29.2), (69, 60.5), (85, 60.5), T("Registration", dx=-2)], "about", seg=4, where=0.78)

# ---------------- registrations -> programs ----------------
path([Lf("RegistrationBias"), (66, 49), (66, 43.5), (35, 43.5), T("Program", dx=2)], "suggests", seg=2, where=0.2)
path([Lf("Registration", dy=-1), (65, 65.5), (65, 56), (34, 56), B("Program", dx=1)], "concerns", seg=2, where=0.35)
path([Lf("Registration", dy=1), (64.5, 67.5), (64.5, 58), (35, 58), T("ClassGroup", dx=2)], "is enrolled in", seg=2, where=0.65, side="below")

# ---------------- programs -> follow-up (buses) ----------------
busCG, busCS, busREG = 27, 34, 70
path([B("ClassGroup", dx=-2), (31, 74), (busCG, 74), (busCG, 92), R("ClassWeek")], "is followed by", seg=3, where=0.5, comp=True, fs=4.9)
path([(busCG, 92), (busCG, 100.5), R("ClassMaterial")], "has", seg=1, where=0.5)
path([(busCG, 100.5), (busCG, 109), R("WeekQuestion")], "has", seg=1, where=0.5)
path([(busCG, 109), (busCG, 117.5), R("ResourceReminder")], "reminds", seg=1, where=0.5)
path([B("ClassSession", dx=-3), (50, 76), (busCS, 76), (busCS, 92), Lf("SessionRating")], "rated by", seg=3, where=0.5)
path([(busCS, 92), (busCS, 100.5), Lf("Attendance")], "records", seg=1, where=0.5)
path([(busCS, 100.5), (busCS, 109), Lf("SessionJoin")], "gives access by", seg=1, where=0.5, fs=5.0)
path([(busCS, 109), (busCS, 117.5), Lf("CandidateAbsence")], "missed in", seg=1, where=0.5)
path([R("WeeklyCurriculum"), (62, 49), (62, 79), (75.5, 79), (75.5, 90.5), Lf("ProgramProgress", dy=-1.5)], "is at", seg=1, where=0.5, side="right")

# ---------------- registrations -> follow-up (bus) ----------------
path([B("Registration"), (87, 77), (busREG, 77), (busREG, 93.5), Lf("ProgramProgress", dy=1.5)], "progresses in", seg=3, where=0.5)
for n, lab in [("Quiz", "answers"), ("QuizAgentMessage", "talks with"), ("FollowupSend", "receives"),
               ("CandidateFeedback", "gives"), ("Certificate", "obtains")]:
    y = pos[n][1]
    path([(busREG, y-8.5 if n != "Quiz" else 93.5), (busREG, y), Lf(n)], lab, seg=1, where=0.5)
for n, lab in [("Attendance", "has"), ("SessionJoin", "receives"), ("CandidateAbsence", "announces")]:
    path([(busREG, pos[n][1]), R(n)], lab, seg=0, where=0.5)

# legend note
ax.text(3, 140.3, "Filled diamond: composition (ClassGroup owns its weeks, materials and questions).  Multiplicities are shown in the package diagrams.",
        fontsize=5.6, color="#4B5563", va="center")
import os
os.makedirs("pk", exist_ok=True)
fig.savefig("pk/class_6_interactions.png", dpi=220)
fig.savefig("pk/class_6_interactions.svg")
fig.savefig("pk/class_6_interactions.pdf")
print("ok")
