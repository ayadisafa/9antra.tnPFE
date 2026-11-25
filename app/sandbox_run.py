"""Start the test copy: the application on a sample centre of its own, where nothing it sends leaves this computer.

    python -m app.sandbox_run            on http://127.0.0.1:8010 (the sample centre is made the first time)
    python -m app.sandbox_run --fresh    from a new sample centre

Everything the real application could reach is cut here, before the application is imported: the mail server and the
mailbox, WhatsApp, the SMS phone, Firebase, Facebook. The copy has its own database and folders in data/test_copy;
the real app.db is only read once, for the admins' sign-ins. See app/services/sandbox.py.
"""
import os
import shutil
import sys

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(PROJECT, "data", "test_copy")
FOLDERS = ("EMAIL_FILES_DIR", "CLASS_FILES_DIR", "PROGRAM_ICONS_DIR", "BRAND_DIR", "FEEDBACK_DIR", "BACKUP_DIR", "SOCIAL_DIR")


def environment(port: int, host: str = "127.0.0.1") -> dict:
    """What the copy runs with: its own data, fake ways out (they are caught in sandbox.install), no real key."""
    values = {
        "SANDBOX": "1", "TEST_COPY_FOLDER": FOLDER, "TEST_COPY_PORT": str(port),
        "DATABASE_URL": "sqlite:///" + os.path.join(FOLDER, "app.db").replace(os.sep, "/"),
        "TEST_COPY_ACCOUNTS_FROM": os.path.join(PROJECT, "app.db"),
        "PUBLIC_BASE_URL": f"http://{host}:{port}",
        "ENV_FILE": os.path.join(FOLDER, "env.txt"),
        "FIREBASE_CREDENTIALS_PATH": os.path.join(FOLDER, "no_firebase_key.json"),
        # Ways out that look connected, so the application behaves as the real one; sandbox.install catches them all.
        "SMTP_EMAIL": "centre@test-copy.local", "SMTP_PASSWORD": "test-copy",
        "IMAP_EMAIL": "", "IMAP_PASSWORD": "",
        "WHATSAPP_TOKEN": "test-copy", "WHATSAPP_PHONE_ID": "test-copy", "WHATSAPP_TEMPLATE": "",
        "SMS_GATEWAY_URL": "http://sms.test-copy.local", "SMS_GATEWAY_USER": "test-copy", "SMS_GATEWAY_PASSWORD": "test-copy",
        "SMS_SIGNING_KEY": "", "FACEBOOK_PAGE_ACCESS_TOKEN": "", "VAPID_PRIVATE_KEY": "",
    }
    for name in FOLDERS:
        values[name] = os.path.join(FOLDER, name.lower().removesuffix("_dir"))
    return values


def main() -> None:
    port = int(os.getenv("TEST_COPY_PORT") or 8010)
    host = os.getenv("TEST_COPY_HOST") or "127.0.0.1"
    if "--fresh" in sys.argv:
        shutil.rmtree(FOLDER, ignore_errors=True)
    os.makedirs(FOLDER, exist_ok=True)
    os.environ.update(environment(port, host))          # python-dotenv never overrides these: the real keys stay out
    os.chdir(PROJECT)
    sys.path.insert(0, PROJECT)
    import uvicorn

    uvicorn.run("app.main:app", host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
