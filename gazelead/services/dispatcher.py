"""Hybrid LinkedIn dispatcher, daily IST quota safety limiter & HMAC-SHA256 webhooks."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
import requests

from gazelead.auth_bridge import record_audit_log
from gazelead.services.crypto_vault import decrypt_secret
from gazelead.services.smtp_rotation import send_fallback_email

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_DAILY_CONNECTION_CAP = 25
DEFAULT_DAILY_DM_CAP = 40


def today_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def get_rep_quota(db: Any, rep_id: str) -> dict[str, Any]:
    date_str = today_ist()
    doc = db["gazelead_dispatch_quotas"].find_one({"rep_id": rep_id, "date_ist": date_str})
    if not doc:
        doc = {
            "rep_id": rep_id,
            "date_ist": date_str,
            "connections_sent_count": 0,
            "dms_sent_count": 0,
            "daily_cap": DEFAULT_DAILY_CONNECTION_CAP,
            "daily_dm_cap": DEFAULT_DAILY_DM_CAP,
            "warmup_mode": False,
        }
        db["gazelead_dispatch_quotas"].insert_one(doc)
    out = dict(doc)
    out.pop("_id", None)
    return out


def consume_quota(db: Any, rep_id: str, kind: str = "connection") -> tuple[bool, dict[str, Any], str]:
    """Enforce daily IST connection/DM velocity caps to protect LinkedIn profiles."""
    quota = get_rep_quota(db, rep_id)
    if kind == "connection":
        if quota["connections_sent_count"] >= quota["daily_cap"]:
            return (
                False,
                quota,
                f"Daily IST connection safety cap reached ({quota['connections_sent_count']}/{quota['daily_cap']}). Resume tomorrow to protect this LinkedIn account.",
            )
        db["gazelead_dispatch_quotas"].update_one(
            {"rep_id": rep_id, "date_ist": quota["date_ist"]},
            {"$inc": {"connections_sent_count": 1}},
        )
    else:
        if quota["dms_sent_count"] >= quota.get("daily_dm_cap", DEFAULT_DAILY_DM_CAP):
            return (
                False,
                quota,
                f"Daily IST DM safety cap reached ({quota['dms_sent_count']}/{quota.get('daily_dm_cap', DEFAULT_DAILY_DM_CAP)}).",
            )
        db["gazelead_dispatch_quotas"].update_one(
            {"rep_id": rep_id, "date_ist": quota["date_ist"]},
            {"$inc": {"dms_sent_count": 1}},
        )
    return True, get_rep_quota(db, rep_id), ""


def get_webhook_config(db: Any) -> dict[str, str]:
    doc = db["gazelead_integrations"].find_one({"provider_key": "linkedin_webhook"})
    default_secret = getattr(settings, "GAZELEAD_WEBHOOK_SECRET", "syncgaze-webhook-dev-secret")
    if not doc:
        return {"url": "", "platform": "HeyReach / Unipile / n8n", "secret": default_secret}
    secret = default_secret
    if doc.get("api_key_enc"):
        try:
            secret = decrypt_secret(doc["api_key_enc"])
        except Exception:
            pass
    return {
        "url": doc.get("endpoint_url", ""),
        "platform": doc.get("platform", "HeyReach / Unipile / n8n"),
        "secret": secret,
    }


def sign_payload(secret: str, raw_bytes: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), raw_bytes, hashlib.sha256).hexdigest()


def verify_webhook_signature(db: Any, raw_bytes: bytes, signature_header: str) -> bool:
    if not signature_header:
        return False
    cfg = get_webhook_config(db)
    expected = sign_payload(cfg["secret"], raw_bytes)
    provided = signature_header.replace("sha256=", "").strip()
    return hmac.compare_digest(expected, provided)


def dispatch_lead(
    db: Any,
    *,
    lead: dict[str, Any],
    actor: dict[str, Any],
    mode: str,
    base_url: str,
) -> dict[str, Any]:
    """Execute hybrid LinkedIn dispatch (`copilot_connection`, `copilot_dm`, `webhook`, `smtp_fallback`)."""
    now = datetime.now(timezone.utc)
    rep_id = lead.get("assigned_to_id") or actor["user_id"]
    bp_url = f"{base_url.rstrip('/')}/blueprint/{lead.get('blueprint_slug', '')}/"

    if mode in ("copilot_connection", "extension_connection"):
        ok, quota, err = consume_quota(db, rep_id, kind="connection")
        if not ok:
            return {"ok": False, "error": err, "quota": quota, "status_code": 429}
        db["gazelead_leads"].update_one(
            {"_id": lead["_id"]},
            {
                "$set": {
                    "status": "connection_sent",
                    "timestamps.connection_sent_at": now,
                    "timestamps.last_touch_at": now,
                    "updated_at": now,
                }
            },
        )
        action = "extension_sent" if mode == "extension_connection" else "copilot_copied"
        record_audit_log(
            db,
            actor_id=actor["user_id"],
            actor_name=actor["name"],
            actor_role=actor["role"],
            action=action,
            lead_id=str(lead["_id"]),
            summary=f"Dispatched Touch 1 Connection Note to {lead['contact_name']} ({lead['company_name']}).",
            metadata={"mode": mode, "quota_used": quota["connections_sent_count"]},
        )
        return {
            "ok": True,
            "mode": mode,
            "new_status": "connection_sent",
            "copy_text": lead["connection_note"],
            "blueprint_url": bp_url,
            "quota": quota,
        }

    if mode in ("copilot_dm", "extension_dm"):
        ok, quota, err = consume_quota(db, rep_id, kind="dm")
        if not ok:
            return {"ok": False, "error": err, "quota": quota, "status_code": 429}
        copy_text = f"{lead['solution_dm']}\n\nBlueprint: {bp_url}"
        db["gazelead_leads"].update_one(
            {"_id": lead["_id"]},
            {
                "$set": {
                    "status": "solution_sent",
                    "timestamps.last_touch_at": now,
                    "updated_at": now,
                }
            },
        )
        action = "extension_sent" if mode == "extension_dm" else "copilot_copied"
        record_audit_log(
            db,
            actor_id=actor["user_id"],
            actor_name=actor["name"],
            actor_role=actor["role"],
            action=action,
            lead_id=str(lead["_id"]),
            summary=f"Dispatched Touch 2 Solution DM + Blueprint link to {lead['contact_name']} ({lead['company_name']}).",
            metadata={"mode": mode, "blueprint_url": bp_url},
        )
        return {
            "ok": True,
            "mode": mode,
            "new_status": "solution_sent",
            "copy_text": copy_text,
            "blueprint_url": bp_url,
            "quota": quota,
        }

    if mode == "webhook":
        cfg = get_webhook_config(db)
        payload = {
            "event": "gazelead.lead_approved_dispatch",
            "lead_id": str(lead["_id"]),
            "company_name": lead["company_name"],
            "company_domain": lead["company_domain"],
            "contact_name": lead["contact_name"],
            "linkedin_url": lead.get("linkedin_url", ""),
            "pillar": lead["pillar"],
            "matched_case_study": lead["matched_case_study"],
            "connection_note": lead["connection_note"],
            "solution_dm": lead["solution_dm"],
            "blueprint_url": bp_url,
        }
        raw = json.dumps(payload).encode("utf-8")
        sig = sign_payload(cfg["secret"], raw)
        pushed_live = False
        note = "Signed payload staged in dry-run outbox (configure Webhook URL in Integrations for live push)."
        if cfg["url"]:
            try:
                resp = requests.post(
                    cfg["url"],
                    data=raw,
                    headers={
                        "Content-Type": "application/json",
                        "X-SyncGaze-Signature": f"sha256={sig}",
                    },
                    timeout=8,
                )
                pushed_live = resp.status_code < 300
                note = f"Webhook returned HTTP {resp.status_code}."
            except Exception as exc:
                note = f"Webhook call failed ({type(exc).__name__}); payload recorded in outbox."

        db["gazelead_outbox"].insert_one(
            {
                "channel": "linkedin_webhook",
                "platform": cfg["platform"],
                "endpoint": cfg["url"] or "(dry-run)",
                "lead_id": str(lead["_id"]),
                "company_name": lead["company_name"],
                "status": "sent_live" if pushed_live else "queued_dry_run",
                "signature_prefix": sig[:12],
                "body_preview": json.dumps(payload)[:400],
                "created_at": now,
            }
        )
        record_audit_log(
            db,
            actor_id=actor["user_id"],
            actor_name=actor["name"],
            actor_role=actor["role"],
            action="webhook_pushed",
            lead_id=str(lead["_id"]),
            summary=f"Pushed {lead['company_name']} to {cfg['platform']} webhook ({'live' if pushed_live else 'dry-run'}).",
            metadata={"note": note, "pushed_live": pushed_live},
        )
        return {"ok": True, "mode": mode, "pushed_live": pushed_live, "note": note, "signature": sig[:16]}

    if mode == "smtp_fallback":
        to_email = lead.get("contact_email", "").strip()
        if not to_email:
            return {"ok": False, "error": "Lead has no contact email for SyncGaze Mail fallback.", "status_code": 400}
        subject = f"3-step workflow architecture for {lead['company_name']}"
        body = (
            f"Hi {lead['contact_name'].split()[0]},\n\n"
            f"Sent a brief note on LinkedIn regarding {lead['company_name']}'s workflow. Sharing the same "
            f"engineering note here in case email is easier:\n\n"
            f"{lead['solution_dm']}\n\n"
            f"1-Page Blueprint: {bp_url}\n\n"
            f"— SyncGaze Engineering (https://syncgaze.in | info@syncgaze.in)"
        )
        outbox_rec = send_fallback_email(
            db,
            to_email=to_email,
            subject=subject,
            body_text=body,
            lead_id=str(lead["_id"]),
            company_name=lead["company_name"],
        )
        record_audit_log(
            db,
            actor_id=actor["user_id"],
            actor_name=actor["name"],
            actor_role=actor["role"],
            action="smtp_fallback_sent",
            lead_id=str(lead["_id"]),
            summary=f"Queued SyncGaze Mail SMTP fallback ({outbox_rec['from_account']} → {to_email}) [{outbox_rec['status']}].",
            metadata={"status": outbox_rec["status"], "from": outbox_rec["from_account"]},
        )
        return {"ok": True, "mode": mode, "outbox_status": outbox_rec["status"], "from_account": outbox_rec["from_account"]}

    return {"ok": False, "error": f"Unknown dispatch mode: {mode}", "status_code": 400}
