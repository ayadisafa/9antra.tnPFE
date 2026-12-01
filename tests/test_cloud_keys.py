"""Several Gemini keys, of both kinds (Google AI Studio "AIza…" on the Gemini API, Google Cloud express "AQ.…" on
Vertex AI), a key never in an address nor on a page, and the local model when Gemini does not answer: for the program
PDF reader (it once put every key, commas and all, in its address), the assistants (what the local model writes to a
candidate waits for the admin), the reminder writer. Google and the local model are FAKED here: nothing leaves this
machine."""
import testenv
DB = testenv.prepare("cloud_keys")

import requests
def _no_web(*a, **k): raise AssertionError("a test tried to reach the web")
requests.get = _no_web; requests.post = _no_web

import json
import os
import pathlib
import app.main as main
main.start_firebase_listener = lambda: None
main.start = lambda: None
from fastapi.testclient import TestClient
from app.database import SessionLocal
from app.models import User, UserSession
from app.services import auth, cloud_answer, cloud_model, cloud_reply, email_assistant as ea, test_book
from app.services.translation_seed import MORE, SEED
import app.api.program as program_api
check = testenv.Checks()

ea.model_available = lambda: False
ea.llm_json = lambda *a, **k: None
db = SessionLocal()
db.query(UserSession).delete(); db.query(User).delete(); db.commit()
auth._admin_exists = False
auth.create_user(db, email="admin@test.local", name="Test Admin", password="cloud-keys-1", role=auth.ADMIN)
admin = TestClient(main.app, follow_redirects=False)
admin.post("/login", data={"email": "admin@test.local", "password": "cloud-keys-1"})

KEY_A = "AIzaSyTESTkeyNUMBERone00000000000000001"
KEY_Q = "AQ.Ab8TESTexpressKEYtwo_0000000000000000002"
KEY_C = "AIzaSyTESTkeyNUMBERthree000000000000003"
ALL = (KEY_A, KEY_Q, KEY_C)


class Answer:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.text = json.dumps(body)

    def json(self):
        return self._body


def said(text):
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}}]}


REFUSED = {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT",
                     "details": [{"reason": "API_KEY_INVALID"}]}}
SPENT = {"error": {"status": "RESOURCE_EXHAUSTED", "details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}
calls, plan, leaked = [], {}, []


def google(url, data=None, headers=None, timeout=None):
    key, model = headers["x-goog-api-key"], url.split("/models/")[1].split(":")[0]
    where = "vertex" if "aiplatform.googleapis.com" in url else "studio"
    if any(secret in url for secret in ALL) or "key=" in url:
        leaked.append(url)
    calls.append((key, where, model))
    what = plan.get((key, where, model), plan.get((key, where), plan.get(key, "ok")))
    if what == "refused":
        return Answer(400, REFUSED)
    if what == "spent":
        return Answer(429, SPENT)
    if what == "missing":
        return Answer(404, {"error": {"status": "NOT_FOUND"}})
    return Answer(200, said(plan.get("text", "ok")))


def fresh():
    calls.clear()
    for table in (cloud_model._resting, cloud_model._where, cloud_model._heard):
        table.clear()


def ask(**kw):
    return cloud_model.generate([{"role": "user", "parts": [{"text": "hello"}]}], **kw)


# ---- A. The keys ----
os.environ["GEMINI_API_KEY"] = f' "{KEY_A}", {KEY_Q};{KEY_C}\n{KEY_A} '
check("A1 keys separated by commas, spaces, semicolons or lines, quotes taken off, each once", cloud_model.keys() == [KEY_A, KEY_Q, KEY_C],
      [cloud_model.masked(key) for key in cloud_model.keys()])
check("A2 a key is shown by its first and last letters only", cloud_model.masked(KEY_Q) == "AQ.Ab8…0002" and KEY_Q not in cloud_model.masked(KEY_Q))
os.environ["GEMINI_API_KEY"] = "key-one, key-two"
check("A3 short keys still count (as the older suites write them)", cloud_model.keys() == ["key-one", "key-two"])
os.environ["GEMINI_API_KEY"] = ", ".join(ALL)

# ---- B. Google, faked ----
requests.post = google
fresh()
plan.clear(); plan.update({KEY_A: "refused", (KEY_Q, "studio"): "refused"})
content = ask()
check("B1 a key refused on both services is left; an express key answers on Vertex AI", cloud_model.text_of(content) == "ok"
      and [(where, key) for key, where, _ in calls] == [("studio", KEY_A), ("vertex", KEY_A), ("vertex", KEY_Q)]
      and cloud_model.last_source() == "gemini", [(cloud_model.masked(k), w) for k, w, _ in calls])
check("B2 a key is never put in an address", not leaked, leaked[:1])
calls.clear()
ask()
check("B3 the refused key rests (every model) and the express key goes straight to Vertex AI", [(key, where) for key, where, _ in calls] == [(KEY_Q, "vertex")],
      [(cloud_model.masked(k), w) for k, w, _ in calls])
states = {item["key"]: item for item in cloud_model.key_states()}
check("B4 what the admin sees of each key", states[cloud_model.masked(KEY_A)]["state"] == "refused" and states[cloud_model.masked(KEY_Q)]["state"] == "ok"
      and states[cloud_model.masked(KEY_Q)]["service"] == "Vertex AI" and states[cloud_model.masked(KEY_C)]["state"] == "untried", states)
plan[(KEY_Q, "vertex", cloud_model.WRITING[0])] = "spent"
calls.clear()
content = ask()
check("B5 the express key's daily quota spent: the next key answers", cloud_model.text_of(content) == "ok"
      and [(key, where) for key, where, _ in calls] == [(KEY_Q, "vertex"), (KEY_C, "studio")], [(cloud_model.masked(k), w) for k, w, _ in calls])
fresh(); plan.clear(); plan[(KEY_A, "studio", "gemini-x-missing")] = "missing"
content = ask(models=["gemini-x-missing", cloud_model.WRITING[0]])
check("B6 a model that does not exist: the next model", cloud_model.text_of(content) == "ok"
      and [model for _, _, model in calls] == ["gemini-x-missing", cloud_model.WRITING[0]], calls)

fresh(); plan.clear()
for key in ALL:
    for where in ("studio", "vertex"):
        for model in cloud_model.WRITING:
            plan[(key, where, model)] = "spent"
content = ask()
check("B7 the usual models spent with every key: an older model (its own free quota) answers before the local model",
      cloud_model.text_of(content) == "ok" and cloud_model.last_source() == "gemini" and calls[-1][2] == cloud_model.LAST[0], calls[-3:])

# ---- C. The local model when Gemini does not answer ----
local_asked = []


def local_chat(messages, *, shape=None, as_json=False, temperature=0.2, max_tokens=1500, context=4096):
    local_asked.append({"messages": messages, "shape": shape, "as_json": as_json, "context": context})
    return local_answer[0]


ea.local_chat = local_chat
local_answer = ['{"reply": "Bonjour"}']
fresh(); plan.clear(); plan.update({KEY_A: "refused", KEY_Q: "refused", KEY_C: "spent"})
ea.model_available = lambda: True
content = ask(system="Be short.", schema={"type": "OBJECT", "properties": {"reply": {"type": "STRING"}}, "required": ["reply"]})
check("C1 every key refused or spent: the local model answers instead", cloud_model.json_of(content) == {"reply": "Bonjour"}
      and cloud_model.last_source() == "local", (content, cloud_model.last_source()))
check("C2 it gets the same instructions and the shape asked, in its own words", local_asked and local_asked[-1]["messages"][0] == {"role": "system", "content": "Be short."}
      and local_asked[-1]["shape"] == {"type": "object", "properties": {"reply": {"type": "string"}}, "required": ["reply"]}, local_asked[-1:])
local_asked.clear()
check("C3 never for the application's lookups (tools)", ask(tools=[{"name": "facts", "description": "x"}]) is None and not local_asked)
check("C4 never when the caller says so (the level check waits for Gemini)", ask(local=False) is None and not local_asked)
os.environ["LOCAL_FALLBACK"] = "off"
check("C5 LOCAL_FALLBACK=off switches it off", ask() is None and not local_asked)
os.environ["LOCAL_FALLBACK"] = "on"
ea.model_available = lambda: False
check("C6 the local model not installed: None, the callers do as before", ask() is None and cloud_model.last_source() == "")
ea.model_available = lambda: True
check("C7 the web search never goes to the local model", cloud_model.search("formation python tunis") is None and not local_asked)
saved_keys = os.environ["GEMINI_API_KEY"]
os.environ["GEMINI_API_KEY"] = ""
check("C8 no key at all: nothing is tried (the callers keep their own ways)", ask() is None and not local_asked)
os.environ["GEMINI_API_KEY"] = saved_keys
ea.model_available = lambda: False

# ---- D. What the local model writes to a candidate waits for the admin ----
class Facts:
    def declaration(self):
        return {"name": "facts", "description": "The price", "parameters": {"type": "OBJECT", "properties": {}}}

    def run(self, **kw):
        return {"price": "390 DT"}


turns = []


def scripted(contents, **kw):
    turns.append(kw)
    if kw.get("tools") and len(turns) == 1:
        cloud_model._source.set("gemini")
        return {"role": "model", "parts": [{"functionCall": {"name": "facts", "args": {}}}]}
    if kw.get("tools"):
        cloud_model._source.set("gemini")
        return {"role": "model", "parts": [{"text": "done"}]}
    cloud_model._source.set("local")
    return {"role": "model", "parts": [{"text": json.dumps({"reply": "Bonjour, le prix est de 390 DT par mois.", "language": "fr", "route": "answer",
                                                            "sensitive": "none", "asks": [{"ask": "le prix", "answered": True, "evidence": ["390 DT"]}]})}]}


real_generate = cloud_model.generate
cloud_model.generate = scripted
found = cloud_answer.answer("Quel est le prix ?", {"facts": Facts()}, "candidate")
cloud_model.generate = real_generate
check("D1 the answer says the local model wrote it", found is not None and found.get("local") is True and found["covered"], found)
made = cloud_reply.as_found(found) if found else {}
check("D2 ...so it is never sent alone: a draft, saying why", made.get("confidence", 1) < cloud_reply.SURE and "local model" in (made.get("blocker") or ""), made)
same = dict(found or {}, local=False)
check("D3 the same answer from Gemini, every point checked, may go alone", cloud_reply.as_found(same)["confidence"] == cloud_reply.SURE
      and cloud_reply.as_found(same)["blocker"] is None)

# ---- E. The program PDF reader ----
class Page:
    def __init__(self, text):
        self.text = text

    def extract_text(self):
        return self.text


class FakePdf:
    def __init__(self, stream):
        self.pages = [Page("Our trainings 2027\nData Science Express - 3 months - 390 DT a month online\nWeek 1: Python")]


program_api.PdfReader = FakePdf
from app.services import catalogue_reader
catalogue_reader.read = lambda data: []           # not the catalogue's layout
PROGRAMS = json.dumps({"programs": [{"name": "Data Science Express", "description": "Data in practice", "total_duration_days": 90,
                                     "price_online": 390, "price_onsite": 490, "levels": []}]})


def upload():
    return admin.post("/programs/upload", files={"file": ("other-layout.pdf", b"%PDF-1.4 fake", "application/pdf")})


fresh(); plan.clear(); plan["text"] = PROGRAMS
page = upload()
check("E1 Gemini reads a PDF of another layout, with several keys", page.status_code == 200 and "Data Science Express" in page.text
      and "Read by the local model" not in page.text and calls and all("key=" not in str(call) for call in calls), page.text[:300])
check("E2 no key on the page, no address with a key", not leaked and not any(secret in page.text for secret in ALL))
fresh(); plan.clear(); plan.update({KEY_A: "refused", KEY_Q: "refused", KEY_C: "refused"})
ea.model_available = lambda: True
local_answer[0] = PROGRAMS
local_asked.clear()
page = upload()
check("E3 Gemini refuses every key: the local model reads it, and the page says so", "Data Science Express" in page.text
      and "Read by the local model on this computer" in page.text and local_asked and local_asked[-1]["as_json"], page.text[:300])
local_answer[0] = None
page = upload()
check("E4 neither can read it: a plain sentence, no technical text, no key", program_api.NOT_READ_KEYS in page.text.replace("&#39;", "'")
      and "Gemini API" not in page.text and not any(secret in page.text for secret in ALL), page.text[page.text.find("alert"):][:400])
os.environ["GEMINI_API_KEY"] = ""
local_answer[0] = PROGRAMS
page = upload()
check("E5 no key at all: the local model still reads it", "Data Science Express" in page.text and "Read by the local model" in page.text)
local_answer[0] = None
page = upload()
check("E6 ...and when it cannot, the sentence says where the keys go", program_api.NOT_READ in page.text.replace("&#39;", "'"))
os.environ["GEMINI_API_KEY"] = ", ".join(ALL)
ea.model_available = lambda: False
source = pathlib.Path(testenv.PROJECT, "app", "api", "program.py").read_text(encoding="utf-8")
check("E7 the old reader that put the keys in its address is gone", "call_gemini_api_direct" not in source and "?key=" not in source)

# ---- F. Settings: each key, masked, and a test ----
fresh(); plan.clear(); plan.update({KEY_A: "ok", (KEY_Q, "studio"): "refused", KEY_C: "spent"})
answer = admin.post("/settings/cloud-keys/test")
from urllib.parse import unquote_plus
check("F1 “Test the keys” asks each key and says how many answered", "2 of 3 Gemini keys answered" in unquote_plus(answer.headers.get("location", "")),
      unquote_plus(answer.headers.get("location", "")))
states = {item["key"]: item["state"] for item in cloud_model.key_states()}
check("F2 the states: the first answers, the express one on Vertex AI, the third has used its quota",
      states == {cloud_model.masked(KEY_A): "ok", cloud_model.masked(KEY_Q): "ok", cloud_model.masked(KEY_C): "spent"}, states)
page = admin.get("/settings").text
check("F3 Settings lists each key by its first and last letters, never whole", all(cloud_model.masked(key) in page for key in ALL)
      and not any(key in page for key in ALL) and "Test the keys" in page and "Vertex AI" in page)
check("F4 ...and says the local model takes over when Gemini does not answer", "the local model on this computer takes over" in page)

# ---- G. Who never uses the local model, and the words ----
setup = pathlib.Path(testenv.PROJECT, "app", "services", "program_setup.py").read_text(encoding="utf-8")
check("G1 the level check questions wait for Gemini (written and checked by the same small model, a level could be wrong)",
      setup.count("local=False)) or {}") == 2)
writer = pathlib.Path(testenv.PROJECT, "app", "services", "reminder_writer.py").read_text(encoding="utf-8")
reminders_page = pathlib.Path(testenv.PROJECT, "app", "templates", "reminders.html").read_text(encoding="utf-8")
check("G2 a reminder the local model wrote says so", '"local" if cloud_model.last_source() == "local"' in writer and "rm-said-local" in reminders_page)
NEW = [program_api.NOT_READ, program_api.NOT_READ_KEYS, "Read by the local model on this computer, because Gemini did not answer: check each program before you save it.",
       "Written by the local model on this computer, because Gemini did not answer: read it before it goes.",
       "Written by the local model on this computer, because the online writer did not answer: read it carefully and change what you want.",
       "Each key is used in turn: when one has used its free quota, the next one takes over.", "It answers", "Refused by Google", "Free quota used up",
       "Not tried yet", "Test the keys", "No Gemini key is written in .env (GEMINI_API_KEY, separated by commas).",
       "When Gemini does not answer (every key used up or refused), the local model on this computer takes over where it can, more slowly. What it writes to a candidate always waits for you.",
       "The local model on this computer does not stand in for Gemini (LOCAL_FALLBACK=off in .env).",
       "Without a cloud model key (GEMINI_API_KEY in .env; several keys separated by commas), questions are read with word rules only."]
words = {**SEED, **MORE}
missing = [text for text in NEW if text not in words or not all(words[text])]
check("G3 every new text has its French and Arabic", not missing, missing)
phrases = json.loads(pathlib.Path(testenv.PROJECT, "app", "services", "dynamic_phrases.json").read_text(encoding="utf-8"))
check("G4 the test's notice too", any(item.get("en") == "{0} of {1} Gemini keys answered." and item.get("fr") and item.get("ar") for item in phrases))
check("G5 “Ollama” is never written on a page", not any("ollama" in text.lower() for text in NEW))
news = [item for entry in test_book.NEWS for item in entry["items"] if item["key"] in ("new:gemini-keys", "new:local-model")]
check("G6 What's new has both tests, in three languages", len(news) == 2 and all(item["title"][lang] and item["expect"][lang] for item in news for lang in ("en", "fr", "ar")))

requests.post = _no_web
check.done()
