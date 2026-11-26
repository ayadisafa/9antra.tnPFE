from pkgdraw import *

NOTE = "Each class shows its main attributes; the full list is in the appendix. Filled diamond: composition. Dashed arrow: uses an enumeration."

def column_page(fname, title, pkgname, groups, k, bw, fs, links, gap=4.2, top=19):
    p = Page(title, pkgname, k=k, bw=bw, fs=fs)
    n = len(groups)
    bottoms = []
    inner_w = 92 / n
    for i, (gname, members) in enumerate(groups):
        x0 = 4 + i * inner_w; x1 = x0 + inner_w - 1
        xc = (x0 + x1) / 2
        y = top
        for m in members:
            p.cls(m, xc, y)
            y += p.height(m) + gap
        p.subpkg(x0, 12.2, x1, max(y - gap + 2.0, 40), gname)
        bottoms.append(max(y - gap + 2.0, 40))
    p.pkg(3, 7, 97, max(bottoms) + 1.5)
    links(p)
    p.note(NOTE)
    p.save(fname)
    return p

# ---------- package 3 ----------
def l3(p):
    a = p.P("ClassMaterial", "B"); p.link([a, p.P("WeekQuestion", "T")], "generates", ma="1", mb="0..*", side="right")
    a = p.P("ProgramProgress", "B"); p.link([a, p.P("EngagementLevel", "T")], "level", dashed=True, arrow=True, side="right")
column_page("class_3_learning_follow_up_analysis", "Class diagram (3/6) - Package \"Learning follow-up & analysis\"",
            "Learning follow-up & analysis",
            [("Course and questions", ["ClassWeek", "ClassMaterial", "WeekQuestion", "Quiz", "QuizAgentMessage"]),
             ("Sessions", ["SessionJoin", "Attendance", "CandidateAbsence", "ResourceReminder", "FollowupSend"]),
             ("Feedback", ["CandidateFeedback", "SessionRating", "Certificate", "FeedbackAnswer"]),
             ("Analysis", ["ProgramProgress", "EngagementLevel", "AdviceSnooze"])],
            k=5, bw=21.2, fs=5.0, links=l3, gap=6.0, top=17.0)

# ---------- package 4 ----------
def l4(p):
    B = p.box
    a = p.P("EmailThread", "B"); p.link([a, p.P("CandidateEmail", "T")], "contains", ma="1", mb="1..*", comp=True, side="right")
    a = p.P("KnowledgeEntry", "B"); p.link([a, p.P("FaqItem", "T")], "answers", ma="1", mb="0..*", side="right")
    a = p.P("EmailTemplate", "B"); p.link([a, p.P("EmailFile", "T")], "attaches", ma="0..*", mb="0..*", side="right")
    a = p.P("CandidateEmail", "L", 0.5); t = p.P("EmailFile", "R", 0.5)
    gx = (B["EmailFile"][2] + B["CandidateEmail"][0]) / 2
    p.link([a, (gx, a[1]), (gx, t[1]), t], "attaches", ma="0..*", mb="0..*", seg=1, side="rot")
column_page("class_4_communication_ai_assistant", "Class diagram (4/6) - Package \"Communication & AI assistant\"",
            "Communication & AI assistant",
            [("Messages", ["Notification", "AdminReminder", "TeamMessage", "EmailTemplate", "EmailFile"]),
             ("Inbox", ["EmailThread", "CandidateEmail", "MailboxState", "ProfessorAnswer"]),
             ("AI assistant", ["KnowledgeEntry", "FaqItem", "ChatLine", "AgentRun"])],
            k=5, bw=27.0, fs=5.6, links=l4, gap=6.0, top=17.0)

# ---------- package 5 ----------
def l5(p):
    a = p.P("User", "B"); p.link([a, p.P("UserSession", "T")], "opens", ma="1", mb="0..*", comp=True, side="right")
    a = p.P("SocialPost", "B"); p.link([a, p.P("SocialAsset", "T")], "shows", ma="0..*", mb="0..1", side="right")
column_page("class_5_administration_website_market", "Class diagram (5/6) - Package \"Administration, website & market\"",
            "Administration, website & market",
            [("Security and system", ["User", "UserSession", "EditLog", "SystemSettings", "TestMark"]),
             ("Website and languages", ["WebsiteItem", "WebsiteCheck", "UiTranslation", "TextTranslation"]),
             ("Market and social media", ["MarketOffer", "MarketSignal", "NewsItem", "SocialPost", "SocialAsset"])],
            k=5, bw=27.0, fs=5.6, links=l5, gap=6.0, top=17.0)
print("ok")
