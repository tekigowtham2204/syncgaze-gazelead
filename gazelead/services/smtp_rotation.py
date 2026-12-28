"""mail.syncgaze.in multi-SMTP account rotation sender with safe dry-run outbox logging."""
from __future__ import annotations

from datetime import datetime, timezone
from email.message import EmailMessage
import smtplib
from typing import Any

from gazelead.services.crypto_vault import decrypt_secret

_ROTATION_INDEX = 0


def _get_smtp_config(db: Any) -> dict[str, Any]:
    doc = db["gazelead_integrations"].find_one({"provider_key": "mail_syncgaze_smtp"})
    if not doc:
        return {}
    return {
        "host": doc.get("smtp_host") or "mail.syncgaze.in",
        "port": int(doc.get("smtp_port") or 587),
        "accounts": [u.strip() for u in (doc.get("smtp_users") or "").split(",") if u.strip()],
        "password": decrypt_secret(doc.get("api_key_enc", "")) if doc.get("api_key_enc") else "",
    }


def send_fallback_email(
    db: Any,
    *,
    to_email: str,
    subject: str,
    body_text: str,
    lead_id: str = "",
    company_name: str = "",
) -> dict[str, Any]:
    """Send 5-day unaccepted LinkedIn follow-up via rotated SyncGaze Mail SMTP.

    When SMTP credentials are not configured in Admin Integrations, safely records
    the queued email into `gazelead_outbox` with status `queued_dry_run` so teams can
    verify templates and delivery cadence before flipping live sending on.
    """
    global _ROTATION_INDEX
    cfg = _get_smtp_config(db)
    accounts = cfg.get("accounts") or ["info@syncgaze.in"]
    sender = accounts[_ROTATION_INDEX % len(accounts)]
    _ROTATION_INDEX += 1

    now = datetime.now(timezone.utc)
    if cfg.get("password") and cfg.get("host") and to_email:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = f"SyncGaze Engineering <{sender}>"
        msg["To"] = to_email
        msg.set_content(body_text)
        try:
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=10) as server:
                server.starttls()
                server.login(sender, cfg["password"])
                server.send_message(msg)
            status = "sent_live"
            error_msg = ""
        except Exception as exc:
            status = "failed"
            error_msg = str(exc)
    else:
        status = "queued_dry_run"
        error_msg = ""

    record = {
        "channel": "syncgaze_mail_smtp",
        "from_account": sender,
        "to_email": to_email,
        "subject": subject,
        "body_preview": body_text[:400],
        "lead_id": lead_id,
        "company_name": company_name,
        "status": status,
        "error": error_msg,
        "created_at": now,
    }
    db["gazelead_outbox"].insert_one(record)
    return record
