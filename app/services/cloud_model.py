"""The cloud model (Gemini) that reads questions for Yasmine and the email assistant, and catalogues of another layout:
one client, several keys, and the local model on this computer when Gemini does not answer.

GEMINI_API_KEY in .env holds one key or several, separated by commas (spaces, semicolons or new lines work too). A key
from Google AI Studio ("AIza…") is used on the Gemini API, a Google Cloud key in express mode ("AQ.…") on Vertex AI;
a key that one of them refuses is tried once on the other, and the one that took it is remembered. A key goes in a
header, never in an address, and is never written in a message or a log: only its first and last letters (`masked`).

Google counts the free quota per key and per model: when one is used up (HTTP 429) that key rests for that model only
(until Google's daily reset for a daily quota, else the delay Google gives) and the next key takes over, then the next
model; a key refused (401, 403, or "API key not valid") rests a day for every model. Nothing here decides anything: it
sends what it is given and returns what the model said, or None.

When Gemini gives nothing (every key spent or refused, no connection, no model), the same request goes to the local
model on this computer, slower (`ask_local`, through email_assistant.local_chat), unless the caller says not to
(`local=False`: the level check questions wait for Gemini). A request that needs the application's lookups (tools) or
the web (search) is not given to it. `last_source()` says who answered the last request of this thread: "gemini",
"local" or "". The callers keep their own rules: what the local model writes to a candidate always waits for the admin
(cloud_reply.as_found).

CLOUD_MODEL=off in .env switches Gemini off for everyone; LOCAL_FALLBACK=off switches off the local model here.
"""
from __future__ import annotations

import contextvars
import json
import logging
import os
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone

logger = logging.getLogger(__name__)

READING = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]      # picking the lookups: the lighter model first
WRITING = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]      # writing the answer
MODELS = WRITING
# Tried last, before the local model: other models have their own free quota per key, and a service may not have the
# models above (a missing one costs one refusal, then the next).
LAST = ["gemini-3-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite"]
STUDIO = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"     # Google AI Studio keys
VERTEX = "https://aiplatform.googleapis.com/v1/publishers/google/models/{model}:generateContent"  # Google Cloud express keys
URL = STUDIO
SERVICES = {"studio": "Gemini API", "vertex": "Vertex AI"}
TIMEOUT = 40
_resting: dict[tuple[str, str], float] = {}   # (key, model or "*") -> until when it rests (time.time())
_used: dict[str, int] = {}                    # "YYYY-MM-DD" -> calls that got an answer
_where: dict[str, str] = {}                   # key -> "studio" | "vertex": the service that took it
_heard: dict[str, dict] = {}                  # key -> {"state": "ok" | "refused" | "spent" | "silent", "at"}
_source = contextvars.ContextVar("cloud_source", default="")
_lock = threading.Lock()


def keys() -> list[str]:
    """The keys of GEMINI_API_KEY, in their order, each once."""
    found = []
    for part in re.split(r"[\s,;]+", os.getenv("GEMINI_API_KEY") or ""):
        part = part.strip().strip('"').strip("'")
        if part and part not in found:
            found.append(part)
    return found


def masked(key: str) -> str:
    """A key as it may be shown: its first and last letters only."""
    return f"{key[:6]}…{key[-4:]}" if len(key) > 12 else "…"


def available() -> bool:
    return (os.getenv("CLOUD_MODEL") or "on").lower() != "off" and bool(keys())


def local_on() -> bool:
    return (os.getenv("LOCAL_FALLBACK") or "on").lower() != "off"


def last_source() -> str:
    """Who answered the last request of this thread: "gemini", "local" or "" (nobody)."""
    return _source.get()


def used_today() -> int:
    return _used.get(date.today().isoformat(), 0)


def _next_reset() -> float:
    """Google's daily quotas start again at midnight, Pacific time (08:00 UTC in winter): a little after it."""
    now = datetime.now(timezone.utc)
    reset = now.replace(hour=8, minute=5, second=0, microsecond=0)
    return (reset if reset > now else reset + timedelta(days=1)).timestamp()


def _refused(response) -> bool:
    """Google says the key itself is not good here (not the request, not the quota)."""
    if response.status_code in (401, 403):
        return True
    text = response.text or ""
    return response.status_code == 400 and any(words in text for words in (
        "API_KEY_INVALID", "API key not valid", "API key expired", "API keys are not supported", "API_KEY_SERVICE_BLOCKED"))


def _rest(key: str, model: str, response) -> None:
    text = response.text or ""
    if _refused(response):
        until, model, state = time.time() + 24 * 3600, "*", "refused"
    elif "PerDay" in text:
        until, state = _next_reset(), "spent"
    else:
        waited = re.search(r'"retryDelay":\s*"(\d+)', text)
        until, state = time.time() + (int(waited.group(1)) + 2 if waited else 60), "spent"
    with _lock:
        _resting[(key, model)] = until
        _heard[key] = {"state": state, "at": time.time()}


def _ready_keys(model: str) -> list[str]:
    now = time.time()
    return [key for key in keys() if _resting.get((key, model), 0) <= now and _resting.get((key, "*"), 0) <= now]


def resting() -> dict:
    """How many keys may still be used now, per model (for the System page)."""
    return {model: len(_ready_keys(model)) for model in WRITING}


def key_states() -> list[dict]:
    """Each key as the admin may see it: masked, the service that took it, and whether it may be used now.
    state: "ok" (it answered), "refused" (Google refuses it), "spent" (its free quota is used up), "untried"."""
    now = time.time()
    found = []
    for key in keys():
        refused_until = _resting.get((key, "*"), 0)
        spent = [_resting.get((key, model), 0) for model in WRITING if _resting.get((key, model), 0) > now]
        heard = (_heard.get(key) or {}).get("state")
        if refused_until > now:
            state, until = "refused", refused_until
        elif spent and len(spent) == len(WRITING):
            state, until = "spent", min(spent)
        else:
            state, until = ("ok" if heard == "ok" else "untried"), 0
        found.append({"key": masked(key), "state": state, "service": SERVICES.get(_where.get(key, ""), ""),
                      "until": datetime.fromtimestamp(until) if until else None})
    return found


def _services(key: str) -> list[str]:
    """Where to send a key: the service that took it, else the one of its kind first and then the other."""
    if key in _where:
        return [_where[key]]
    first = "vertex" if key.startswith("AQ.") else "studio"
    return [first, "studio" if first == "vertex" else "vertex"]


def _call(key: str, model: str, payload: bytes):
    """One request with one key, on its service (the other one too when the first refuses the key). Raises when there
    is no connection."""
    import requests

    response = None
    for service in _services(key):
        response = requests.post((VERTEX if service == "vertex" else STUDIO).format(model=model), data=payload, timeout=TIMEOUT,
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
        if not _refused(response):
            with _lock:
                _where[key] = service          # this service takes this key, whatever it answered
            break
    return response


def generate(contents: list[dict], *, system: str | None = None, tools: list[dict] | None = None,
             schema: dict | None = None, temperature: float = 0.2, models: list[str] | None = None,
             as_json: bool = False, local: bool = True) -> dict | None:
    """One answer of the model: its content ({"role": "model", "parts": [...]}) or None.

    `contents` are Gemini's turns; `tools` function declarations; `schema` asks for JSON of that shape (`as_json`: JSON
    of any shape); `models` in the order to try (WRITING by default). When Gemini gives nothing, the local model answers
    instead (not with `tools`, not with `local=False`); `last_source()` says which."""
    _source.set("")
    if not available():
        return None
    body: dict = {"contents": contents, "generationConfig": {"temperature": temperature}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if tools:
        body["tools"] = [{"functionDeclarations": tools}]
    if schema:
        body["generationConfig"]["responseMimeType"] = "application/json"
        body["generationConfig"]["responseSchema"] = schema
    elif as_json:
        body["generationConfig"]["responseMimeType"] = "application/json"
    found = _post(body, models or WRITING)
    if found:
        _source.set("gemini")
        return found["content"]
    if local and not tools:
        return ask_local(contents, system=system, schema=schema, as_json=as_json, temperature=temperature)
    return None


def ask_local(contents: list[dict], *, system: str | None = None, schema: dict | None = None, as_json: bool = False,
              temperature: float = 0.2, max_tokens: int | None = None) -> dict | None:
    """The same request to the local model on this computer: its content, as Gemini gives it, or None (switched off,
    not installed, not answering). Only the text of the turns is given to it."""
    _source.set("")
    if not local_on():
        return None
    from app.services import email_assistant

    if not email_assistant.model_available():
        return None
    messages = [{"role": "system", "content": system}] if system else []
    for turn in contents or []:
        text = "\n".join(part["text"] for part in turn.get("parts", []) if isinstance(part, dict) and part.get("text"))
        if text:
            messages.append({"role": "assistant" if turn.get("role") == "model" else "user", "content": text})
    if not messages or messages[-1]["role"] != "user":
        return None
    shape = _json_schema(schema) if schema else None
    if shape:
        messages[-1]["content"] += "\n\nAnswer with one JSON object only, of this shape:\n" + json.dumps(shape, ensure_ascii=False)
    size = sum(len(item["content"]) for item in messages)
    raw = email_assistant.local_chat(messages, shape=shape, as_json=bool(shape) or as_json, temperature=temperature,
                                     max_tokens=max_tokens or (4096 if size > 6000 else 1500),
                                     context=min(16384, max(4096, size // 3 + 2048)))
    if not raw:
        return None
    _source.set("local")
    return {"role": "model", "parts": [{"text": raw}]}


def _json_schema(schema):
    """Gemini's schema (types in capitals) as a JSON schema for the local model."""
    if isinstance(schema, dict):
        return {key: (value.lower() if key == "type" and isinstance(value, str) else _json_schema(value))
                for key, value in schema.items() if key not in ("nullable", "propertyOrdering")}
    if isinstance(schema, list):
        return [_json_schema(item) for item in schema]
    return schema


def search(query: str) -> dict | None:
    """Google, through the model ("grounding with Google Search"): {"text", "sources": [{"title", "url", "site"}]}, or
    None. Only words go: the callers never put a person's name in it (lookups.private_in). Never the local model: it has
    no web."""
    _source.set("")
    if not available() or not (query or "").strip():
        return None
    body = {"contents": [{"role": "user", "parts": [{"text": query.strip()}]}], "tools": [{"google_search": {}}],
            "generationConfig": {"temperature": 0.2}}
    found = _post(body, WRITING)
    if not found:
        return None
    _source.set("gemini")
    sources = []
    for chunk in (found.get("groundingMetadata") or {}).get("groundingChunks") or []:
        web = chunk.get("web") or {}
        if web.get("uri"):
            sources.append({"title": web.get("title") or web.get("domain") or "", "url": web["uri"], "site": web.get("domain") or web.get("title") or ""})
    return {"text": text_of(found.get("content")), "sources": sources}


def _post(body: dict, models: list[str]) -> dict | None:
    """The model's first candidate ({"content", ...}) from the first key and model that answer, or None."""
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    for model in list(models) + [model for model in LAST if model not in models]:
        for key in _ready_keys(model):
            try:
                response = _call(key, model, payload)
            except Exception as error:                      # no connection: no point trying the other keys
                logger.warning("Cloud model unreachable: %s", type(error).__name__)
                return None
            if response.status_code == 200:
                try:
                    candidate = response.json()["candidates"][0]
                    candidate["content"]
                except (KeyError, IndexError, ValueError, TypeError):
                    logger.warning("Cloud model gave no content (%s)", model)
                    break                                   # blocked or empty: the next model
                with _lock:
                    _used[date.today().isoformat()] = used_today() + 1
                    _heard[key] = {"state": "ok", "at": time.time()}
                return candidate
            if response.status_code == 429 or _refused(response):
                _rest(key, model, response)
                continue                                    # this key is spent for this model (or refused): the next key
            if response.status_code in (400, 404, 500, 503):
                break                                       # this model is missing, busy or does not take this: the next model
            logger.warning("Cloud model refused the request (%s): %s", response.status_code, response.text[:200])
            return None
    return None


def test_keys() -> list[dict]:
    """One short question to each key (the first model that answers it), asked by the admin to see which keys work; a
    key that rests is tried anyway. Returns key_states()."""
    payload = json.dumps({"contents": [{"role": "user", "parts": [{"text": "Reply with the word OK."}]}],
                          "generationConfig": {"temperature": 0, "maxOutputTokens": 8}}).encode("utf-8")
    for key in keys():
        with _lock:
            for pair in [pair for pair in _resting if pair[0] == key]:
                _resting.pop(pair, None)
            _where.pop(key, None)
            _heard.pop(key, None)
        for model in WRITING:
            try:
                response = _call(key, model, payload)
            except Exception as error:
                logger.warning("Cloud model unreachable: %s", type(error).__name__)
                return key_states()
            if response.status_code == 200:
                with _lock:
                    _heard[key] = {"state": "ok", "at": time.time()}
                break
            if _refused(response):
                _rest(key, model, response)
                break                                       # refused: for every model
            if response.status_code == 429:
                _rest(key, model, response)
    return key_states()


def text_of(content: dict | None) -> str:
    return "".join(part.get("text", "") for part in (content or {}).get("parts", []) if "text" in part).strip()


def calls_of(content: dict | None) -> list[dict]:
    """The functions the model asks to call: [{"name", "args"}]."""
    return [part["functionCall"] for part in (content or {}).get("parts", []) if "functionCall" in part]


def json_of(content: dict | None) -> dict | None:
    text = text_of(content)
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        found = json.loads(text)
    except ValueError:
        return None
    return found if isinstance(found, dict) else None
