from pkgdraw import *
p = Page("Class diagram (1/6) - Package \"Registrations & payments\"", "Registrations & payments", k=12, bw=26)
p.pkg(3, 7, 97, 136)
X = [17, 50, 83]
p.cls("Activity", X[0], 15); p.cls("Candidate", X[1], 15); p.cls("RegistrationBias", X[2], 15)
y2 = max(p.box[n][3] for n in ("Activity", "Candidate", "RegistrationBias")) + 9
p.cls("Payment", X[0], y2 + 2); p.cls("Registration", X[1], y2); p.cls("PaymentProof", X[2], y2)
y3 = max(p.box[n][3] for n in ("Payment", "Registration", "PaymentProof")) + 10
p.cls("CandidateReminder", X[0], y3); p.cls("RegistrationStatus", X[1] - 0, y3 + 4); p.cls("PaymentStatus", X[2], y3 + 4)
# Candidate *-- Activity
a = p.P("Candidate", "L", 0.35); b = p.P("Activity", "R", 0.35)
p.link([a, (b[0], a[1])], "has", ma="1", mb="0..*", comp=True)
# Candidate -- Registration
a = p.P("Candidate", "B"); b = p.P("Registration", "T")
p.link([a, b], "makes", ma="1", mb="0..*", side="right")
# Registration -- RegistrationBias
a = p.P("Registration", "R", 0.08); b = p.P("RegistrationBias", "L", 0.5)
gx = (p.box["Registration"][2] + p.box["RegistrationBias"][0]) / 2
p.link([a, (gx, a[1]), (gx, b[1]), b], "checked by", ma="1", mb="0..*", seg=1, side="right")
# Registration *-- Payment
a = p.P("Registration", "L", 0.4); b = (p.box["Payment"][2], a[1])
p.link([a, b], "is paid by", ma="1", mb="0..*", comp=True)
# Registration -- PaymentProof
a = p.P("Registration", "R", 0.55); b = (p.box["PaymentProof"][0], a[1])
p.link([a, b], "justified by", ma="0..1", mb="0..*")
# Registration -- CandidateReminder
a = p.P("Registration", "L", 0.85); x = p.box["CandidateReminder"][0] + 22
b = (x, p.box["CandidateReminder"][1])
p.link([a, (x, a[1]), b], "is reminded by", ma="1", mb="0..*", seg=0)
# enums
a = p.P("Registration", "B", 0.4); b = p.P("RegistrationStatus", "T", 0.4)
p.link([a, (a[0], b[1])], "status", dashed=True, arrow=True, side="right")
a = p.P("Registration", "B", 0.8); b = p.P("PaymentStatus", "T", 0.3)
mid = (a[1] + b[1]) / 2
p.link([a, (a[0], mid), (b[0], mid), b], "payment_status", dashed=True, arrow=True, seg=1)
p.note("Each class shows its main attributes; the full list is in the appendix. Filled diamond: composition. Dashed arrow: uses an enumeration.")
p.save("class_1_registrations_payments")
print("ok")
