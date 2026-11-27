"""SMS through an Android phone: the free "SMS Gateway for Android" app (sms-gate.app) sends SMS from the phone's own
SIM and forwards the SMS it receives to this application, signed.

Two ways to reach the phone (Settings, SMS):
- Local server: the app's address on the Wi-Fi (or on Tailscale), http://<phone>:8080, with the username and password
  it shows. An SMS is sent with POST /message.
- Cloud server: https://api.sms-gate.app with the username and password the app shows under "Cloud server": the phone
  can be anywhere with internet. An SMS is sent with POST /3rdparty/v1/messages.

The phone tells this application what happens (an SMS received, sent, delivered, failed) at <here>/sms/webhook, signed
with its signing key (Settings > Webhooks in the app). Those webhooks are added only through the phone's API, never in
the app itself: connect_webhooks() adds one per event. The phone calls the address itself and wants https: Tailscale
gives this computer a private https address that the phone reaches when Tailscale is on the phone too.

Without the phone, an SMS waits in the inbox with a button that opens the messages of the admin's phone, written, and
an iPhone sends them all with its shortcut (services/phone_sms.py).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import threading
import time
from datetime import datetime
from urllib.parse import urlsplit

import requests

logger = logging.getLogger(__name__)

ENV_NAMES = ("SMS_GATEWAY_URL", "SMS_GATEWAY_USER", "SMS_GATEWAY_PASSWORD", "SMS_SIGNING_KEY")
MAX_SKEW = 300
CLOUD_HOST = "api.sms-gate.app"
# What the phone tells this application: an SMS that came in, and what became of each SMS sent (services/delivery.py).
EVENTS = ("sms:received", "sms:sent", "sms:delivered", "sms:failed")


def link(number: str, text: str = "") -> str:
    """An sms: link that opens the phone's Messages with the text written: "?&body=" is read by iPhones and Android phones."""
    from urllib.parse import quote

    return f"sms:{number}" + (f"?&body={quote(text)}" if text else "")


def _env(name: str) -> str:
    return (os.getenv(name) or "").strip()


def address(raw: str | None = None) -> str:
    """The phone's address made usable: "192.168.1.20:8080" -> "http://192.168.1.20:8080", "api.sms-gate.app" -> https."""
    value = (_env("SMS_GATEWAY_URL") if raw is None else str(raw)).strip().rstrip("/")
    if value and "://" not in value:
        host = value.split("/")[0].split(":")[0].lower()
        value = ("https://" if host.endswith("sms-gate.app") else "http://") + value
    return value


def cloud(raw: str | None = None) -> bool:
    """The phone is reached through sms-gate.app's cloud (or a private server of the same kind), not on the Wi-Fi."""
    base = address(raw)
    return bool(base) and ("/3rdparty/v1" in base or (urlsplit(base).hostname or "") == CLOUD_HOST)


def api_root(raw: str | None = None) -> str:
    """Where the phone's API starts: the local address itself, or …/3rdparty/v1 for the cloud."""
    base = address(raw)
    if "/3rdparty/v1" in base:
        return base[: base.index("/3rdparty/v1") + len("/3rdparty/v1")]
    if cloud(base):
        parts = urlsplit(base)
        return f"{parts.scheme}://{parts.netloc}/3rdparty/v1"
    return base


def _auth() -> tuple[str, str]:
    return _env("SMS_GATEWAY_USER"), _env("SMS_GATEWAY_PASSWORD")


def configured() -> bool:
    """SMS go by themselves: the phone's address and its username and password are known."""
    return bool(_env("SMS_GATEWAY_URL") and _env("SMS_GATEWAY_USER") and _env("SMS_GATEWAY_PASSWORD"))


def receives() -> bool:
    """SMS that arrive can be trusted: the signing key is known."""
    return bool(_env("SMS_SIGNING_KEY"))


def send(phone: str, text: str) -> str | None:
    """Send an SMS from the phone. Returns the problem, or None when the phone took it."""
    _last.id = None
    problem, _last.id = send_tracked(phone, text)
    return problem


_last = threading.local()


def last_id() -> str | None:
    """The id of the message this thread sent last (None when it failed): to follow what became of it (services/delivery.py)."""
    return getattr(_last, "id", None)


def _refused(response) -> str:
    if response.status_code == 401:
        return "The phone refused the username or password (401): write the ones its app shows."
    return f"The phone refused the SMS ({response.status_code}): {response.text[:160]}"


def send_tracked(phone: str, text: str) -> tuple[str | None, str | None]:
    """Send an SMS from the phone: (problem or None, the phone's id of the SMS, to follow sms:delivered / sms:failed)."""
    from app.database import let_others_write

    let_others_write()                      # the phone may take seconds: nobody waits for the database meanwhile
    from app.services import whatsapp

    number = whatsapp.normalise(phone)
    if number is None:
        return "This phone number cannot receive an SMS.", None
    if not configured():
        return "No phone is connected for SMS.", None
    root, words = api_root(), (text or "")[:1500]
    body = {"textMessage": {"text": words}, "phoneNumbers": [number], "withDeliveryReport": True}
    # The cloud: /3rdparty/v1/messages. The phone on the Wi-Fi: /message (some versions also /messages).
    addresses = [f"{root}/messages"] if cloud() else [f"{root}/message", f"{root}/messages"]
    try:
        for url in addresses:
            response = requests.post(url, json=body, auth=_auth(), timeout=20)
            if response.status_code != 404:
                break
        if response.status_code in (400, 422) and not cloud():
            # An older app knows only "message" as the text.
            response = requests.post(url, json={"message": words, "phoneNumbers": [number], "withDeliveryReport": True},
                                     auth=_auth(), timeout=20)
    except requests.RequestException as exc:
        if cloud():
            return f"The phone did not answer ({type(exc).__name__}): is it on the internet?", None
        return f"The phone did not answer ({type(exc).__name__}): is it on the same Wi-Fi, with the app open?", None
    if response.status_code >= 300:
        return _refused(response), None
    try:
        sent = response.json().get("id")
    except (ValueError, AttributeError):
        sent = None
    return None, sent


def signature_ok(body: bytes, signature: str | None, timestamp: str | None, now: float | None = None) -> bool:
    """The app signs each SMS it forwards: HMAC-SHA256 of the body followed by the timestamp, with the signing key."""
    key = _env("SMS_SIGNING_KEY")
    if not key or not signature or not timestamp:
        return False
    try:
        if abs((now or time.time()) - int(timestamp)) > MAX_SKEW:
            return False
    except ValueError:
        return False
    expected = hmac.new(key.encode(), body + timestamp.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())


def from_webhook(payload: dict) -> dict | None:
    """{"phone", "text", "sms_id", "when"} of a received SMS, or None for any other event."""
    if (payload or {}).get("event") != "sms:received":
        return None
    part = payload.get("payload") or {}
    phone = part.get("sender") or part.get("phoneNumber") or ""
    text = part.get("message") or ""
    if not phone:
        return None
    return {"phone": str(phone), "text": str(text), "sms_id": str(part.get("messageId") or payload.get("id") or ""),
            "when": part.get("receivedAt")}


# ----------------------------------------------------------------------
# The phone's webhooks: what it tells this application
# ----------------------------------------------------------------------

def webhooks() -> tuple[list[dict] | None, str | None]:
    """([{"id", "url", "event"}], None) as the phone lists them, or (None, the problem)."""
    if not configured():
        return None, "Write the phone's address, username and password first."
    try:
        response = requests.get(f"{api_root()}/webhooks", auth=_auth(), timeout=15)
    except requests.RequestException as exc:
        return None, f"The phone did not answer ({type(exc).__name__})."
    if response.status_code == 401:
        return None, _refused(response)
    if response.status_code >= 300:
        return None, f"The phone did not list its webhooks ({response.status_code})."
    try:
        found = response.json()
    except ValueError:
        return None, "The phone's answer could not be read."
    if isinstance(found, dict):
        found = found.get("webhooks") or found.get("items") or []
    return [hook for hook in found if isinstance(hook, dict)], None


def ours(hooks: list[dict] | None, url: str) -> list[str]:
    """The events the phone already tells at this address."""
    return [event for event in EVENTS if any(hook.get("event") == event and (hook.get("url") or "").rstrip("/") == url.rstrip("/")
                                             for hook in hooks or [])]


def connect_webhooks(url: str) -> tuple[bool, str]:
    """Ask the phone to tell this address every SMS received and what became of each SMS sent (one webhook per event).
    Webhooks of this application at an older address are taken away. (ok, what to tell the admin)."""
    if not configured():
        return False, "Write the phone's address, username and password first, and save."
    if not url:
        return False, "This computer has no address the phone can reach: start Tailscale (see below)."
    hooks, _ = webhooks()                  # None when the phone cannot list them: every event is then asked for
    root, missing = api_root(), []
    try:
        for hook in hooks or []:
            old = (hook.get("url") or "").rstrip("/")
            if hook.get("event") in EVENTS and old.endswith("/sms/webhook") and old != url.rstrip("/") and hook.get("id"):
                requests.delete(f"{root}/webhooks/{hook['id']}", auth=_auth(), timeout=15)
        for event in EVENTS:
            if event in ours(hooks, url):
                continue
            body = {"id": "nantra-" + event.replace(":", "-"), "url": url, "event": event}
            response = requests.post(f"{root}/webhooks", json=body, auth=_auth(), timeout=15)
            if response.status_code in (400, 422):
                # Some servers give the id themselves; the reason is kept when it is not that.
                again = requests.post(f"{root}/webhooks", json={"url": url, "event": event}, auth=_auth(), timeout=15)
                response = again if again.status_code < 300 else response
            if response.status_code == 401:
                return False, _refused(response)
            if response.status_code >= 300:
                missing.append(f"{event} ({response.status_code}) {response.text[:120]}".strip())
    except requests.RequestException as exc:
        return False, f"The phone did not answer ({type(exc).__name__}): same Wi-Fi? app open on “Local server”?"
    if missing:
        advice = (" The phone wants an https address: start Tailscale on this computer and on the phone."
                  if url.startswith("http://") else "")
        return False, "The phone did not take: " + "; ".join(missing)[:400] + advice
    return True, "Done: the phone now tells the application each SMS it receives, and whether each SMS sent was delivered."


def test_connection(url: str | None = None) -> tuple[bool, str]:
    """Ask the phone whether it is there, whether the username and password are right, and what it tells this address."""
    if not configured():
        return False, "Write the phone's address, username and password first."
    if not cloud():
        try:
            response = requests.get(address() + "/health", auth=_auth(), timeout=10)
        except requests.RequestException as exc:
            return False, f"The phone did not answer ({type(exc).__name__}): same Wi-Fi? app open on “Local server”?"
        if response.status_code == 401:
            return False, "The phone answered 401: check the username and password."
        if response.status_code >= 300:
            return False, f"The phone answered {response.status_code}: is this the address its app shows?"
    hooks, problem = webhooks()
    if hooks is None:
        if cloud() or "401" in (problem or ""):
            return False, problem or "The phone did not answer."
        return True, "The phone answers: SMS can go by themselves."
    told = ours(hooks, url) if url else []
    if url and len(told) == len(EVENTS):
        return True, "The phone answers: SMS go by themselves, and it tells the application each SMS it receives."
    if url:
        return True, ("The phone answers: SMS can go by themselves. It does not tell the application yet what it receives: "
                      "press “Connect the SMS coming in”.")
    return True, "The phone answers: SMS can go by themselves."


def save_account(values: dict[str, str]) -> None:
    """Keep the phone's details in the .env file (never in the database) and use them at once. Empty values keep the old ones."""
    from app.services import email_account

    kept = {name: (values.get(name) or "").strip() for name in ENV_NAMES if (values.get(name) or "").strip()}
    if kept:
        email_account._write(kept)
        os.environ.update(kept)


# ----------------------------------------------------------------------
# What the phones did last (shown in Settings › SMS, so the admin sees it works)
# ----------------------------------------------------------------------

def memory(db) -> dict:
    from app.services.settings_service import get_settings

    try:
        found = json.loads(get_settings(db).phone_sms_state or "{}")
    except (TypeError, ValueError):
        found = {}
    return found if isinstance(found, dict) else {}


def remember(db, **values) -> dict:
    """Keep what a phone just did (times as "2026-11-27T10:42:00", UTC). The caller commits."""
    from app.services.settings_service import get_settings

    found = memory(db)
    for name, value in values.items():
        found[name] = value.isoformat(timespec="seconds") if isinstance(value, datetime) else value
    get_settings(db).phone_sms_state = json.dumps(found, ensure_ascii=False)
    return found


def start_test(db, number: str) -> tuple[bool, str]:
    """A test SMS to the admin's own number, the way every SMS goes: by the Android phone at once when it is connected,
    otherwise it waits for the iPhone's shortcut (services/phone_sms.py). It carries a code: when it comes back in (the
    phone passes on what it receives), Settings › SMS says SMS coming in work too. The caller commits."""
    import secrets as _secrets

    from app.services import whatsapp

    to = whatsapp.normalise(number)
    if to is None:
        return False, "Write your own number (like +216 98 123 456) to send yourself a test SMS."
    code = f"{_secrets.randbelow(9000) + 1000}"
    text = f"9antra : SMS de test {code}. Si vous lisez ceci, les SMS de l'application arrivent."
    test = {"code": code, "to": to, "text": text, "at": datetime.utcnow().isoformat(timespec="seconds")}
    if configured():
        problem, sent = send_tracked(to, text)
        test.update(way="android", problem=problem, id=sent, sent_at=None if problem else test["at"])
        remember(db, test=test)
        if problem:
            return False, problem
        return True, "The Android phone took the test SMS: it should reach your phone within a minute."
    test.update(way="iphone")
    remember(db, test=test)
    return True, ("The test SMS waits for your iPhone: run the shortcut “Send 9antra SMS”. "
                  "This page then says it went, and whether it came back in.")


def when(db, name: str) -> datetime | None:
    value = memory(db).get(name)
    try:
        return datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
