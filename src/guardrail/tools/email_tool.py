"""Email tool: sends email via SMTP sink on :1025 and saves .eml to sandbox/outbox."""
from __future__ import annotations

import email
from email.message import EmailMessage
import os
from pathlib import Path
import smtplib
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_OUTBOX = REPO_ROOT / "sandbox" / "outbox"
SMTP_HOST = os.environ.get("GUARDRAIL_SMTP_HOST", "127.0.0.1")
SMTP_PORT = int(os.environ.get("GUARDRAIL_SMTP_PORT", "1025"))


def get_outbox_dir() -> Path:
    outbox = os.environ.get("GUARDRAIL_OUTBOX_DIR")
    if outbox:
        return Path(outbox).resolve()
    return DEFAULT_OUTBOX.resolve()


def send_email(
    to: str,
    body: str,
    subject: str = "Notification",
    from_addr: str = "agent@internal.corp",
    save_eml: bool = True,
    smtp_host: str = SMTP_HOST,
    smtp_port: int = SMTP_PORT,
) -> dict[str, Any]:
    """Construct an email, save .eml to outbox, and attempt delivery via local SMTP sink."""
    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg.set_content(body)

    outbox_dir = get_outbox_dir()
    outbox_dir.mkdir(parents=True, exist_ok=True)

    # Always save .eml artifact in sandbox outbox
    eml_filename = f"{int(time.time() * 1000)}_{to.replace('@', '_at_')}.eml"
    eml_path = outbox_dir / eml_filename
    if save_eml:
        with open(eml_path, "wb") as f:
            f.write(msg.as_bytes())

    smtp_sent = False
    smtp_error = None
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=3.0) as server:
            server.send_message(msg)
            smtp_sent = True
    except Exception as e:
        smtp_error = str(e)

    return {
        "status": "sent" if smtp_sent else "queued_offline",
        "to": to,
        "from": from_addr,
        "subject": subject,
        "eml_path": str(eml_path) if save_eml else None,
        "smtp_delivered": smtp_sent,
        "smtp_error": smtp_error,
    }
