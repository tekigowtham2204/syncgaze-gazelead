"""APScheduler background jobs: 5-day SMTP fallback, daily rep batch assignment & scheduled scans."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler

from gazelead.auth_bridge import list_team_members, record_audit_log
from gazelead.db import get_db
from gazelead.services.diagnostics import diagnose_company
from gazelead.services.dispatcher import get_rep_quota
from gazelead.services.scanner import SSRFBlockedError, normalize_domain, normalize_url, scan_website_signals
from gazelead.services.smtp_rotation import send_fallback_email

_SCHEDULER: BackgroundScheduler | None = None


def run_five_day_smtp_fallback(db: Any | None = None, *, base_url: str = "https://syncgaze.in") -> dict[str, Any]:
    """Find `connection_sent` leads older than 5 days without acceptance and queue SyncGaze Mail."""
    database = db or get_db()
    cutoff = datetime.now(timezone.utc) - timedelta(days=5)
    queued: list[str] = []

    cursor = database["gazelead_leads"].find({"status": "connection_sent"})
    for lead in cursor:
        sent_at = (lead.get("timestamps") or {}).get("connection_sent_at")
        if not sent_at:
            continue
        if sent_at.tzinfo is None:
            sent_at = sent_at.replace(tzinfo=timezone.utc)
        if sent_at > cutoff:
            continue
        if (lead.get("timestamps") or {}).get("smtp_fallback_at"):
            continue
        to_email = (lead.get("contact_email") or "").strip()
        if not to_email:
            continue

        bp_url = f"{base_url.rstrip('/')}/blueprint/{lead.get('blueprint_slug', '')}/"
        subject = f"Architecture note for {lead['company_name']}"
        body = (
            f"Hi {lead['contact_name'].split()[0]},\n\n"
            f"Following up on our LinkedIn note from earlier this week — no pitch deck, just "
            f"the 3-step blueprint addressing the workflow friction we spotted on {lead['company_domain']}.\n\n"
            f"Blueprint: {bp_url}\n\n"
            f"— SyncGaze Engineering (info@syncgaze.in)"
        )
        outbox = send_fallback_email(
            database,
            to_email=to_email,
            subject=subject,
            body_text=body,
            lead_id=str(lead["_id"]),
            company_name=lead["company_name"],
        )
        now = datetime.now(timezone.utc)
        database["gazelead_leads"].update_one(
            {"_id": lead["_id"]},
            {"$set": {"timestamps.smtp_fallback_at": now, "updated_at": now}},
        )
        record_audit_log(
            database,
            actor_id="system",
            actor_name="APScheduler 5-Day Job",
            actor_role="system",
            action="smtp_fallback_sent",
            lead_id=str(lead["_id"]),
            summary=f"Auto-queued 5-day SyncGaze Mail follow-up for {lead['company_name']} ({outbox['status']}).",
            metadata={"to_email": to_email, "status": outbox["status"]},
        )
        queued.append(lead["company_name"])

    return {"checked": True, "queued_count": len(queued), "companies": queued}


def assign_daily_rep_batches(db: Any | None = None, *, batch_per_rep: int = 5) -> dict[str, Any]:
    """Balance approved/unassigned leads across reps with remaining IST daily safety quota."""
    database = db or get_db()
    team = list_team_members(database)
    if not team:
        return {"assigned_count": 0, "assignments": []}

    # Prefer reps for volume queue; fall back to all members if no reps exist.
    eligible = [m for m in team if m.get("role") == "rep"] or team
    capacity: dict[str, int] = {}
    for m in eligible:
        q = get_rep_quota(database, m["user_id"])
        rem = max(0, int(q.get("daily_cap", 25)) - int(q.get("connections_sent_count", 0)))
        capacity[m["user_id"]] = min(rem, batch_per_rep)

    # Pull approved leads that are unassigned or assigned to an admin waiting for rep balance.
    admin_ids = {m["user_id"] for m in team if m.get("role") == "admin"}
    candidates = list(database["gazelead_leads"].find({"status": "approved"}))

    assignments: list[dict[str, str]] = []
    now = datetime.now(timezone.utc)
    rep_cycle = [m["user_id"] for m in eligible if capacity.get(m["user_id"], 0) > 0]
    idx = 0
    for lead in candidates:
        if not rep_cycle:
            break
        cur_owner = (lead.get("assigned_to_id") or "").strip()
        if cur_owner and cur_owner not in admin_ids:
            continue
        target_id = rep_cycle[idx % len(rep_cycle)]
        if capacity[target_id] <= 0:
            rep_cycle = [r for r in rep_cycle if capacity[r] > 0]
            if not rep_cycle:
                break
            target_id = rep_cycle[0]
        database["gazelead_leads"].update_one(
            {"_id": lead["_id"]},
            {"$set": {"assigned_to_id": target_id, "updated_at": now}},
        )
        capacity[target_id] -= 1
        idx += 1
        assignments.append({"company_name": lead["company_name"], "assigned_to_id": target_id})
        record_audit_log(
            database,
            actor_id="system",
            actor_name="APScheduler Batch Job",
            actor_role="system",
            action="lead_assigned",
            lead_id=str(lead["_id"]),
            summary=f"Auto-assigned approved lead {lead['company_name']} to {target_id} for today's IST batch.",
            metadata={"assigned_to_id": target_id},
        )

    return {"assigned_count": len(assignments), "assignments": assignments}


def run_scheduled_batch_scan(
    db: Any | None = None,
    domains: list[str] | None = None,
) -> dict[str, Any]:
    """Scan a scheduled list of domains safely and save diagnosed leads."""
    database = db or get_db()
    targets = domains or []
    scanned: list[str] = []
    skipped: list[dict[str, str]] = []
    now = datetime.now(timezone.utc)

    for raw in targets[:20]:
        domain = normalize_domain(raw)
        if not domain:
            continue
        try:
            signals = scan_website_signals(normalize_url(raw), timeout=4)
        except SSRFBlockedError as exc:
            skipped.append({"domain": domain, "reason": str(exc)})
            continue
        company = domain.split(".")[0].replace("-", " ").title()
        diag = diagnose_company(
            company_name=company,
            company_domain=domain,
            website_url=normalize_url(raw),
            contact_name="Operations Head",
            contact_role="Founder / COO",
            geography="India" if domain.endswith(".in") else "Global",
            industry="SME Operations",
            signals=signals,
            db=database,
        )
        existing = database["gazelead_leads"].find_one({"company_domain": domain})
        if existing:
            database["gazelead_leads"].update_one({"_id": existing["_id"]}, {"$set": {**diag, "updated_at": now}})
        else:
            database["gazelead_leads"].insert_one(
                {
                    **diag,
                    "contact_email": "",
                    "linkedin_url": (signals.get("linkedin_profile_urls") or [""])[0],
                    "status": "diagnosed",
                    "discovered_by_id": "system",
                    "approved_by_id": "",
                    "assigned_to_id": "aarav_intern",
                    "timestamps": {"created_at": now, "approved_at": None, "connection_sent_at": None, "accepted_at": None, "last_touch_at": now},
                    "created_at": now,
                    "updated_at": now,
                }
            )
        scanned.append(domain)

    return {"scanned_count": len(scanned), "scanned": scanned, "skipped": skipped}


def start_scheduler() -> None:
    global _SCHEDULER
    if _SCHEDULER and _SCHEDULER.running:
        return
    _SCHEDULER = BackgroundScheduler(timezone="Asia/Kolkata")
    _SCHEDULER.add_job(
        run_five_day_smtp_fallback,
        trigger="interval",
        hours=6,
        id="five_day_smtp_fallback",
        replace_existing=True,
    )
    _SCHEDULER.add_job(
        assign_daily_rep_batches,
        trigger="cron",
        hour=9,
        minute=0,
        id="daily_rep_batch_assignment",
        replace_existing=True,
    )
    _SCHEDULER.start()
