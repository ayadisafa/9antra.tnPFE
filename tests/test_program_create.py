"""The "Add a program" form (POST /programs/create) creates the program and tells the admin, and every notification the
application writes uses fields the notifications table has (the form once failed with a 500: 'type' is an invalid
keyword argument for Notification). COPY of the database; nothing leaves this machine."""
import ast
import os
import pathlib
import testenv
testenv.prepare("program_create")
check = testenv.Checks()

import app.main as main
main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from app.database import SessionLocal
from app.models import Notification, Program, User, UserSession
from app.services import auth

db = SessionLocal()
db.query(UserSession).delete(); db.query(User).delete(); db.commit()
auth._admin_exists = False
auth.create_user(db, email="admin@test.local", name="Test Admin", password="program-create-1", role=auth.ADMIN)
admin = TestClient(main.app, follow_redirects=False)
admin.post("/login", data={"email": "admin@test.local", "password": "program-create-1"})

# A. A new program from the form
name = "Underwater Basket Weaving for Robots"
before = db.query(Program).count()
response = admin.post("/programs/create", data={
    "name": name, "description": "Weaving baskets under water, taught to robots.", "price_online": "0", "price_onsite": "0",
    "total_duration_days": "60", "hours_per_week": "6", "training_hours": "40", "supervision_hours": "8",
    "class_session_time": "Saturday from 9:00 until 13:00"})
check("A1 the form answers with a redirect, not an error", response.status_code == 303, f"{response.status_code} {response.text[:300]}")
check("A2 it goes back to the programs", response.headers.get("location") == "/programs/all", response.headers.get("location"))
db.expire_all()
made = db.query(Program).filter(Program.name == name).first()
check("A3 the program is saved", made is not None and db.query(Program).count() == before + 1)
check("A4 it waits for approval", made is not None and made.is_approved is False)
check("A5 a price of 0 takes the usual price", made is not None and (made.price_online or 0) > 0 and (made.price_onsite or 0) > 0,
      made and (made.price_online, made.price_onsite))
check("A6 the hours are kept", made is not None and (made.hours_per_week, made.training_hours, made.supervision_hours) == (6, 40, 8))
note = db.query(Notification).filter(Notification.program_id == (made.id if made else None)).first()
check("A7 the admin is told", note is not None and note.category == "PROGRAM_APPROVAL" and note.recipient_role == "admin"
      and not note.is_read, note and (note.category, note.recipient_role, note.is_read))
check("A8 the notice names the program and opens it", note is not None and name in note.message
      and note.action_url == f"/programs/{made.id}", note and (note.message, note.action_url))
listed = admin.get("/admin/api/notifications?unread_only=true")
check("A9 the notice shows among the admin's unread notifications", listed.status_code == 200 and name in listed.text,
      f"{listed.status_code} {listed.text[:300]}")

# B. The same program again goes to the one already there
again = admin.post("/programs/create", data={"name": name, "description": ""})
check("B1 the same name opens the existing program", again.status_code == 303 and again.headers.get("location") == f"/programs/{made.id}",
      f"{again.status_code} {again.headers.get('location')}")
db.expire_all()
check("B2 no second program is made", db.query(Program).filter(Program.name == name).count() == 1)

# C. Every Notification(...) in the application uses real fields
fields = {attribute.key for attribute in inspect(Notification).attrs}
wrong = []
for path in pathlib.Path(testenv.PROJECT, "app").rglob("*.py"):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", None)) == "Notification":
            wrong += [f"{path.relative_to(testenv.PROJECT)}:{node.lineno} {k.arg}" for k in node.keywords if k.arg and k.arg not in fields]
check("C1 no notification is written with a field the table does not have", not wrong, ", ".join(wrong))

db.close()
check.done()
