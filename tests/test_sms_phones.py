"""SMS on an Android phone and on an iPhone (27 November).

Android ("SMS Gateway for Android"): the address written any way ("192.168.1.20:8080", "api.sms-gate.app"), sending by
the local server (POST /message) or the cloud (POST /3rdparty/v1/messages), the webhooks added by the application
itself (the phone's app has no screen for them), signed calls (received, delivered, failed), "Last heard".
iPhone (Shortcuts): every SMS waiting with its own "done" link (GET or POST, never sent twice), the button that opens
the shortcut, the SMS it passes on: a sender given as a number, "00216…", several numbers, an email (iMessage) or the
contact's name; the admin's own messages from people who are not of the centre are never kept; the same SMS passed on
twice is kept once. The test SMS to oneself, by either phone, and its coming back in.
The phone is FAKED (nothing leaves this machine). Runs on a COPY of the database."""
import testenv
DB = testenv.prepare("sms_phones")

import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import requests

import app.main as main
main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient
from app.database import SessionLocal
from app.models import Candidate, Professor, User, UserSession
from app.models.candidate_email import CandidateEmail
from app.models.notification import Notification
from app.models.team_message import TeamMessage
from app.services import auth, email_assistant, email_threads as et, phone_sms, sms, whatsapp_inbox

results = []


def check(label, condition, detail=""):
    results.append(bool(condition))
    print(("PASS " if condition else "FAIL ") + label + ("" if condition else f"   <-- {detail}"), flush=True)


queued = []
email_assistant.queue_processing = lambda message_id: queued.append(message_id)
et.smtp_configured = lambda: True
db = SessionLocal()
db.query(UserSession).delete(); db.query(User).delete(); db.commit()
auth._admin_exists = False
admin_row = auth.create_user(db, email="admin.sms@example.com", name="Leila Admin", password="correct horse battery", role=auth.ADMIN)
admin_row.phone = "+216 98 700 700"
db.commit()
client = TestClient(main.app, follow_redirects=False)
client.post("/login", data={"email": "admin.sms@example.com", "password": "correct horse battery"})
anonymous = TestClient(main.app, follow_redirects=False)


class Answer:
    def __init__(self, status=200, body=None, text=""):
        self.status_code, self._body, self.text = status, body, text or json.dumps(body or {})

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


class FakePhone:
    """The SMS Gateway app, as the docs say it answers (sms-gate.app)."""

    def __init__(self, *, cloud=False, old=False):
        self.cloud, self.old, self.calls, self.hooks, self.sent = cloud, old, [], {}, 0

    def post(self, url, json=None, auth=None, timeout=None):
        self.calls.append(("POST", url, json, auth))
        if url.endswith("/webhooks"):
            hook_id = (json or {}).get("id") or f"srv-{len(self.hooks)}"
            self.hooks[hook_id] = {"id": hook_id, "url": json["url"], "event": json["event"]}
            return Answer(201, self.hooks[hook_id])
        if self.cloud and url.endswith("/3rdparty/v1/messages") or not self.cloud and url.endswith("/message"):
            if self.old and "textMessage" in (json or {}):
                return Answer(400, {"message": "message is required"})
            self.sent += 1
            return Answer(202, {"id": f"msg-{self.sent}", "state": "Pending"})
        return Answer(404, {"message": "not found"})

    def get(self, url, auth=None, timeout=None):
        self.calls.append(("GET", url, None, auth))
        if url.endswith("/health"):
            return Answer(200, {"status": "pass"})
        if url.endswith("/webhooks"):
            return Answer(200, list(self.hooks.values()))
        return Answer(404, {})

    def delete(self, url, auth=None, timeout=None):
        self.calls.append(("DELETE", url, None, auth))
        self.hooks.pop(url.rsplit("/", 1)[-1], None)
        return Answer(204, None, "")


def use(phone):
    requests.post, requests.get, requests.delete = phone.post, phone.get, phone.delete
    return phone


def phone_env(url, user="sms", password="secret-pass", key="sign-key"):
    os.environ.update(SMS_GATEWAY_URL=url, SMS_GATEWAY_USER=user, SMS_GATEWAY_PASSWORD=password, SMS_SIGNING_KEY=key)


def signed_post(payload, key="sign-key", when=None):
    body = json.dumps(payload).encode()
    stamp = str(int(when or time.time()))
    signature = hmac.new(key.encode(), body + stamp.encode(), hashlib.sha256).hexdigest()
    return anonymous.post("/sms/webhook", content=body, headers={"X-Signature": signature, "X-Timestamp": stamp,
                                                                  "Content-Type": "application/json"})


# ======================================================================
# A. The phone's address, written any way
# ======================================================================
check("an address without http:// is made usable", sms.address("192.168.1.20:8080") == "http://192.168.1.20:8080")
check("…the cloud's name gets https and its API root", sms.address("api.sms-gate.app") == "https://api.sms-gate.app"
      and sms.api_root("api.sms-gate.app") == "https://api.sms-gate.app/3rdparty/v1" and sms.cloud("api.sms-gate.app"))
check("…a private server written with its API path keeps it", sms.api_root("https://sms.example.org/api/3rdparty/v1/") == "https://sms.example.org/api/3rdparty/v1"
      and sms.cloud("https://sms.example.org/api/3rdparty/v1"))
check("…the phone on the Wi-Fi is not the cloud", not sms.cloud("http://192.168.1.20:8080") and sms.api_root("http://192.168.1.20:8080/") == "http://192.168.1.20:8080")
client.post("/settings/sms", data={"url": "192.168.1.20:8080", "user": "sms", "password": "secret-pass", "key": "sign-key"})
check("Settings saves an address written without http://", os.environ.get("SMS_GATEWAY_URL") == "http://192.168.1.20:8080", os.environ.get("SMS_GATEWAY_URL"))

# ======================================================================
# B. Sending: local server, cloud, an older app
# ======================================================================
phone = use(FakePhone())
phone_env("http://192.168.1.20:8080")
problem, sent_id = sms.send_tracked("98 123 456", "Bonjour")
first = phone.calls[0]
check("local server: POST /message with textMessage, the number the international way, basic auth",
      problem is None and sent_id == "msg-1" and first[1] == "http://192.168.1.20:8080/message"
      and first[2]["textMessage"]["text"] == "Bonjour" and first[2]["phoneNumbers"] == ["+21698123456"] and first[3] == ("sms", "secret-pass"),
      (problem, first))
phone = use(FakePhone(old=True))
problem, sent_id = sms.send_tracked("+21698123456", "Bonjour")
check("an older app that knows only “message”: sent again in its words", problem is None and phone.calls[-1][2].get("message") == "Bonjour", phone.calls)
phone = use(FakePhone(cloud=True))
phone_env("api.sms-gate.app")
problem, sent_id = sms.send_tracked("+21698123456", "Salut")
check("cloud server: POST https://api.sms-gate.app/3rdparty/v1/messages", problem is None and phone.calls[0][1] == "https://api.sms-gate.app/3rdparty/v1/messages", phone.calls)


def refusing(url, json=None, auth=None, timeout=None):
    return Answer(401, {"message": "unauthorized"})


requests.post = refusing
problem, _ = sms.send_tracked("+21698123456", "Salut")
check("a wrong password says so plainly", problem and "username or password" in problem, problem)


def unreachable(*args, **kwargs):
    raise requests.ConnectionError("no route")


requests.post = unreachable
problem, _ = sms.send_tracked("+21698123456", "Salut")
check("a phone that does not answer: the cloud asks about the internet", problem and "internet" in problem, problem)
phone_env("http://192.168.1.20:8080")
problem, _ = sms.send_tracked("+21698123456", "Salut")
check("…the phone on the Wi-Fi asks about the Wi-Fi", problem and "Wi-Fi" in problem, problem)

# ======================================================================
# C. The webhooks: added by the application, one per event, at the https address
# ======================================================================
phone = use(FakePhone())
phone.hooks["old"] = {"id": "old", "url": "https://old-pc.tail9.ts.net/sms/webhook", "event": "sms:received"}
phone.hooks["theirs"] = {"id": "theirs", "url": "https://elsewhere.example/hook", "event": "sms:received"}
phone_sms._tailscale.update(at=9e12, address="https://centre-pc.tail1234.ts.net")
target = "https://centre-pc.tail1234.ts.net/sms/webhook"
answer = client.post("/settings/sms/connect")
events = sorted(hook["event"] for hook in phone.hooks.values() if hook["url"] == target)
check("Connect: one webhook per event at this computer's Tailscale https address", events == sorted(sms.EVENTS), phone.hooks)
check("…the old address of this application is taken away, someone else's webhook is left", "old" not in phone.hooks and "theirs" in phone.hooks, phone.hooks)
check("…and the admin is told it is done", answer.status_code == 303 and "notice=" in answer.headers["location"], answer.headers.get("location"))
before = len([call for call in phone.calls if call[0] == "POST"])
client.post("/settings/sms/connect")
check("connecting again adds nothing twice", len([call for call in phone.calls if call[0] == "POST"]) == before and len(phone.hooks) == 5, phone.hooks)
ok, said = sms.test_connection(target)
check("Test the phone: it answers and tells the application what it receives", ok and "each SMS it receives" in said, said)
phone_sms._tailscale.update(at=9e12, address=None)
page = client.get("/settings").text
check("without Tailscale, the card says the phone wants https", "The phone wants an https address" in page)
phone_sms._tailscale.update(at=9e12, address="https://centre-pc.tail1234.ts.net")

# ======================================================================
# D. Signed calls of the Android phone: received, delivered, failed
# ======================================================================
lina = Candidate(full_name="Lina Ben Salah", email="lina.sms@example.com", phone="50 222 333")
sami = Candidate(full_name="Sami Gharbi", email="sami.sms@example.com", phone="+216 29 444 555")
teacher = Professor(name="Nour Professeur", email="nour.sms@example.com", phone="22 555 666")
db.add_all([lina, sami, teacher]); db.commit()
answer = signed_post({"event": "sms:received", "id": "env-1", "payload": {"messageId": "in-1", "message": "Bonjour, à quelle heure samedi ?",
                                                                          "sender": "+21650222333", "receivedAt": "2026-11-27T09:00:00Z"}})
db.expire_all()
kept = db.query(CandidateEmail).filter(CandidateEmail.message_id == "sms:in-1").first()
check("an SMS received by the Android phone joins the candidate's SMS discussion, for the assistant", answer.json().get("kept") == 1 and kept is not None
      and kept.candidate_id == lina.id and kept.channel == "sms" and kept.id in queued, answer.text)
check("…and Settings says when the phone was last heard", sms.when(db, "android_heard_at") is not None and "Last heard from the phone" in client.get("/settings").text)
bad = anonymous.post("/sms/webhook", content=b'{"event":"sms:received"}', headers={"X-Signature": "00", "X-Timestamp": str(int(time.time()))})
check("an unsigned call is refused", bad.status_code == 403)
problem = whatsapp_inbox.send_sms(db, lina, "Votre séance est samedi à 9h.", kind="reminder")
db.commit()
out = db.query(CandidateEmail).filter(CandidateEmail.channel == "sms", CandidateEmail.direction == "outbound", CandidateEmail.candidate_id == lina.id).first()
signed_post({"event": "sms:delivered", "payload": {"messageId": out.external_id, "recipient": "+21650222333", "deliveredAt": "2026-11-27T09:01:00Z"}})
db.expire_all()
check("sent by the phone, then “delivered” when it says so", out.status == "sent" and db.get(CandidateEmail, out.id).delivery == "delivered", (out.status, out.delivery))

# ======================================================================
# E. The iPhone: every SMS waiting, each with its "done" link
# ======================================================================
for name in ("SMS_GATEWAY_URL", "SMS_GATEWAY_USER", "SMS_GATEWAY_PASSWORD"):
    os.environ[name] = ""
sms_out = whatsapp_inbox.send_sms(db, sami, "Bonjour Sami, la séance de lundi est à 18h.", kind="reminder")
db.add(TeamMessage(person=f"professor:{teacher.id}", direction="out", channel="sms", body="Rappel : séance lundi", author="Admin", status="to_send"))
db.commit()
secret = phone_sms.token(db)
seen_by = anonymous.get(f"/phone-sms/{secret}/waiting", headers={"host": "centre-pc.tail1234.ts.net"}).json()
done = [item.get("done") for item in seen_by["messages"]]
check("without the Android phone, the SMS waits for the iPhone", sms_out.status == "to_send")
check("each SMS waiting carries its “done” link, on the address the iPhone used", seen_by["count"] == 2
      and all(link and link.startswith(f"https://centre-pc.tail1234.ts.net/phone-sms/{secret}/sent/") for link in done), seen_by)
local = anonymous.get(f"/phone-sms/{secret}/waiting", headers={"host": "127.0.0.1:8000"}).json()
check("…reached through Tailscale's proxy (127.0.0.1), the links use the Tailscale address", local["messages"][0]["done"].startswith("https://centre-pc.tail1234.ts.net/"), local)
check("…and Settings says when the shortcut last asked", sms.when(db, "iphone_asked_at") is not None and "Your shortcut last asked" in client.get("/settings").text)
path = urlsplit(done[0]).path
check("a shortcut left on GET marks it sent too (no SMS twice)", anonymous.get(path).json()["ok"] is True)
check("…a second time says nothing more", anonymous.post(path).json()["ok"] is False)
anonymous.post(urlsplit(done[1]).path)
check("everything went: nothing waits", anonymous.get(f"/phone-sms/{secret}/waiting").json()["count"] == 0)
check("…and Settings says when it last sent", sms.when(db, "iphone_sent_at") is not None)
check("a wrong secret cannot mark anything", anonymous.get(f"/phone-sms/wrong/sent/c-{sms_out.id}").status_code == 404)

# The inbox's button that opens the shortcut, shown on iPhones only.
whatsapp_inbox.send_sms(db, sami, "Rappel : apportez votre ordinateur.", kind="reminder")
db.commit()
inbox = client.get("/inbox").text
check("the inbox offers “Send the SMS from this iPhone”, opening the shortcut by its name",
      "shortcuts://run-shortcut?name=Send%209antra%20SMS" in inbox and "data-ios-only" in inbox)
check("…shown on iPhones only (an iPad sends no SMS)", "/iPhone|iPod/.test(navigator.userAgent)" in inbox)
page = client.get("/settings").text
check("Settings › SMS: the shortcut's steps use “done”, and a “Run the shortcut” button",
      'data-no-i18n>done</code>' in page and "Run the shortcut" in page and "Connect the SMS coming in" in page)

# ======================================================================
# F. The SMS the iPhone receives: who sent it, and the admin's own messages
# ======================================================================
received = f"/phone-sms/{secret}/received"


def pass_on(number, text):
    return anonymous.post(received, json={"number": number, "text": text}).json()


def sms_of(candidate):
    db.expire_all()
    return [row.body for row in db.query(CandidateEmail).filter(CandidateEmail.candidate_id == candidate.id, CandidateEmail.channel == "sms",
                                                                CandidateEmail.direction == "inbound").all()]


check("a candidate's number: kept in their SMS discussion", pass_on("+216 29 444 555", "Est-ce que je peux venir en ligne ?")["kept"] == 1
      and "Est-ce que je peux venir en ligne ?" in sms_of(sami))
check("…written 00216…: the same candidate", pass_on("0021629444555", "Merci beaucoup")["kept"] == 1 and "Merci beaucoup" in sms_of(sami))
check("the iPhone gives the contact's name: found by the name on their file (accents, case)", pass_on("lina ben salah", "Je serai en retard")["kept"] == 1
      and "Je serai en retard" in sms_of(lina))
check("an iMessage from their email: found too", pass_on("lina.sms@example.com", "C'est noté")["kept"] == 1 and "C'est noté" in sms_of(lina))
check("several numbers of one contact: the one that is a candidate's", pass_on("+33 6 11 22 33 44\n50 222 333", "Bien reçu")["kept"] == 1
      and "Bien reçu" in sms_of(lina))
pass_on("+216 50 222 333", "Je serai en retard")
check("the same SMS passed on twice in a few minutes is kept once", sms_of(lina).count("Je serai en retard") == 1, sms_of(lina))
pass_on("+216 22 555 666", "Je ne pourrai pas venir demain")
db.expire_all()
check("a professor's SMS joins the team chat", db.query(TeamMessage).filter(TeamMessage.person == f"professor:{teacher.id}", TeamMessage.direction == "in",
                                                                            TeamMessage.channel == "sms").count() == 1)
notes_before = db.query(Notification).count()
messages_before = db.query(CandidateEmail).count()
pass_on("+216 55 000 111", "Tu rentres à quelle heure ce soir ?")
pass_on("Maman", "N'oublie pas le pain")
pass_on("85000", "Votre solde est de 3 DT")
db.expire_all()
check("the admin's own messages (a friend, a contact's name, an operator): nothing kept, nothing shown",
      db.query(Notification).count() == notes_before and db.query(CandidateEmail).count() == messages_before)
heard = sms.memory(db).get("iphone_heard") or {}
check("…Settings only says it was not someone of the centre (no name, no words)", heard.get("kept") is False and heard.get("who") is None
      and "85000" not in json.dumps(sms.memory(db)) and "solde" not in json.dumps(sms.memory(db)), heard)
page = client.get("/settings").text
check("…and a contact's name nobody has is said so, with what to do", "the shortcut gave a name nobody of the centre has" in page or "from someone who is not of the centre" in page)
check("the Android phone (the centre's own) still tells the admin of a stranger", whatsapp_inbox.receive_sms(db, phone="+21655000111", text="Salut", sms_id="x-9") is None
      and db.query(Notification).filter(Notification.title == "SMS from a number that is not a candidate").count() >= 1)
db.rollback()
check("a shortcut posting a list of numbers works too", anonymous.post(received, json={"number": ["+216 29 444 555"], "text": "Liste"}).json()["kept"] == 1)
check("…an empty number or text is refused", anonymous.post(received, json={"number": "", "text": "x"}).status_code == 400)
check("…a wrong secret sees nothing", anonymous.post("/phone-sms/wrong/received", json={"number": "+21629444555", "text": "x"}).status_code == 404)

# ======================================================================
# G. The test SMS to oneself
# ======================================================================
client.post("/settings/sms/test-sms", data={"number": ""})
db.expire_all()
test = sms.memory(db).get("test") or {}
check("without the Android phone, the test SMS (to the admin's own number) waits for the iPhone", test.get("way") == "iphone" and test.get("to") == "+21698700700"
      and test.get("code") and test["code"] in test.get("text", ""), test)
listed = anonymous.get(f"/phone-sms/{secret}/waiting").json()
check("…it comes first in the shortcut's list", listed["messages"][0]["id"] == "x-test" and listed["messages"][0]["number"] == "+21698700700", listed)
anonymous.get(urlsplit(listed["messages"][0]["done"]).path)
db.expire_all()
check("…the shortcut sent it: Settings says so", (sms.memory(db).get("test") or {}).get("sent_at") and "from your iPhone" in client.get("/settings").text)
kept = pass_on("+216 29 444 555", f"Mon code est {test['code']}")
db.expire_all()
check("a candidate's SMS that only holds the same digits stays theirs", kept["kept"] == 1 and not (sms.memory(db).get("test") or {}).get("back_at"), kept)
pass_on("+216 98 700 700", test["text"])
db.expire_all()
check("…and when it comes back in, SMS coming in work too", (sms.memory(db).get("test") or {}).get("back_at") and "It came back in" in client.get("/settings").text)
check("a number that cannot be one is refused", "error=" in client.post("/settings/sms/test-sms", data={"number": "12"}).headers["location"])
phone = use(FakePhone())
phone_env("http://192.168.1.20:8080")
client.post("/settings/sms/test-sms", data={"number": "+216 98 700 700"})
db.expire_all()
test = sms.memory(db).get("test") or {}
check("with the Android phone, the test SMS goes at once", test.get("way") == "android" and test.get("id") == "msg-1" and phone.sent == 1, test)
signed_post({"event": "sms:delivered", "payload": {"messageId": "msg-1", "deliveredAt": "2026-11-27T10:00:00Z"}})
db.expire_all()
check("…and its delivery shows in Settings", (sms.memory(db).get("test") or {}).get("delivered_at") and ", delivered" in client.get("/settings").text)

# ======================================================================
# H. The test copy: the pretend phone never reaches the network
# ======================================================================
from app.services import sandbox

saved = (sms.webhooks, sms.connect_webhooks, sms.test_connection, sms.send_tracked)
requests.post = requests.get = requests.delete = unreachable
sandbox._hooks.clear()
sms.connect_webhooks, sms.webhooks, sms.test_connection = sandbox._sms_connect, (lambda: (list(sandbox._hooks.values()), None)), (lambda url=None: (True, "ok"))
ok, said = sms.connect_webhooks(target)
check("in the test copy, Connect keeps the webhooks without the network", ok and len(sandbox._hooks) == len(sms.EVENTS))
sms.webhooks, sms.connect_webhooks, sms.test_connection, sms.send_tracked = saved

db.close()
print(f"{sum(results)} of {len(results)} checks passed")
