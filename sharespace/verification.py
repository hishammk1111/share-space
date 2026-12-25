"""Optional mailbox confirmation for local sellers and buyers."""
import hashlib
import hmac
import os
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage

from .market import Problem


def configured():
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM"))


def send_code(email, code):
    message = EmailMessage()
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = email
    message["Subject"] = "Your ShareSpace email verification code"
    message.set_content(f"Enter {code} in ShareSpace within 10 minutes to verify this email address.")
    try:
        with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT") or 587), timeout=8) as client:
            client.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                client.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
            client.send_message(message)
    except (ValueError, OSError, smtplib.SMTPException) as exc:
        raise Problem("Email delivery failed. Try again later.", 503) from exc


def verify_email(db, user, form):
    db.execute("BEGIN IMMEDIATE")
    uid = user["id"]
    if db.execute("SELECT verified FROM users WHERE id=?", (uid,)).fetchone()[0]:
        return {"verified": True}
    row = db.execute("SELECT * FROM email_codes WHERE user_id=?", (uid,)).fetchone()
    key = db.execute("SELECT secret FROM review_key").fetchone()[0]
    now = int(time.time())
    if form.get("action") == "send":
        if not configured():
            raise Problem("Email delivery is not configured for this installation.", 503)
        if row and now - row["sent"] < 60:
            raise Problem("Wait one minute before requesting another code.", 429)
        code = f"{secrets.randbelow(1000000):06d}"
        digest = hmac.digest(key, f"{uid}:{code}".encode(), hashlib.sha256)
        send_code(user["email"], code)
        db.execute("INSERT OR REPLACE INTO email_codes VALUES(?,?,?,0)", (uid, digest, now))
        return {"sent": True}
    if form.get("action") != "confirm" or not row or now >= row["sent"]+600 or row["attempts"] >= 5:
        raise Problem("Request a new email code.")
    code = str(form.get("code", "")).strip()
    digest = hmac.digest(key, f"{uid}:{code}".encode(), hashlib.sha256)
    if not hmac.compare_digest(row["digest"], digest):
        db.execute("UPDATE email_codes SET attempts=attempts+1 WHERE user_id=?", (uid,))
        db.commit()  # Keep the failed attempt when the HTTP handler reports an error.
        raise Problem("Incorrect code.")
    db.execute("UPDATE users SET verified=1 WHERE id=?", (uid,))
    db.execute("DELETE FROM email_codes WHERE user_id=?", (uid,))
    return {"verified": True}
