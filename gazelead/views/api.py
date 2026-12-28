"""JSON REST endpoints powering SyncGaze GazeLead UI, Chrome Companion MV3 & webhooks."""
from __future__ import annotations

from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
from typing import Any
import zipfile

from bson import ObjectId
from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from gazelead.auth_bridge import (
    get_current_actor,
    list_team_members,
    record_audit_log,
    require_role,
    set_current_actor,
)
from gazelead.catalog import CASE_STUDIES, PILLARS
from gazelead.db import get_backend_label, get_db
from gazelead.jobs.scheduler import assign_daily_rep_batches, run_five_day_smtp_fallback
from gazelead.services.blueprint_gen import upsert_blueprint_for_lead
from gazelead.services.crypto_vault import encrypt_secret, mask_secret
from gazelead.services.diagnostics import diagnose_company
from gazelead.services.discovery import (
    _try_proxycurl_enrich,
    discover_leads,
    parse_batch_import,
)
from gazelead.services.dispatcher import (
    dispatch_lead,
    get_rep_quota,
    verify_webhook_signature,
)
from gazelead.services.linter import lint_sequence, rewrite_engineering_tone
from gazelead.services.scanner import (
    SSRFBlockedError,
    normalize_domain,
    normalize_url,
    scan_website_signals,
)


def _with_extension_cors(response: HttpResponse) -> HttpResponse:
    response["Access-Control-Allow-Origin"] = "*"
    response["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response["Access-Control-Allow-Headers"] = "Content-Type, X-GazeLead-Actor"
    return response


def _json_body(request: HttpRequest) -> dict[str, Any]:
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}


def _iso(val: Any) -> str | None:
    if isinstance(val, datetime):
        return val.isoformat()
    return val if isinstance(val, str) else None


def _serialize_lead(
    doc: dict[str, Any],
    bp_views: dict[str, int] | None = None,
    bp_pub: dict[str, bool] | None = None,
) -> dict[str, Any]:
    slug = doc.get("blueprint_slug", "")
    ts = doc.get("timestamps") or {}
    return {
        "id": str(doc["_id"]),
        "company_name": doc.get("company_name", ""),
        "company_domain": doc.get("company_domain", ""),
        "website_url": doc.get("website_url", ""),
        "contact_name": doc.get("contact_name", ""),
        "contact_role": doc.get("contact_role", ""),
        "contact_email": doc.get("contact_email", ""),
        "linkedin_url": doc.get("linkedin_url", ""),
        "geography": doc.get("geography", "India"),
        "industry": doc.get("industry", ""),
        "signals": doc.get("signals") or {},
        "pillar": doc.get("pillar", "web_apps"),
        "pillar_label": doc.get(
            "pillar_label",
            PILLARS.get(doc.get("pillar", "web_apps"), {}).get("label", ""),
        ),
        "pain_score": doc.get("pain_score", 0),
        "detected_symptom": doc.get("detected_symptom", ""),
        "operational_bottleneck": doc.get("operational_bottleneck", ""),
        "proposed_architecture": doc.get("proposed_architecture") or [],
        "matched_case_study": doc.get("matched_case_study", ""),
        "matched_case_study_name": doc.get("matched_case_study_name", ""),
        "connection_note": doc.get("connection_note", ""),
        "solution_dm": doc.get("solution_dm", ""),
        "followup_dm": doc.get("followup_dm", ""),
        "copy_engine": doc.get("copy_engine", "deterministic_engine"),
        "lint_report": doc.get("lint_report") or {},
        "blueprint_slug": slug,
        "blueprint_views": (bp_views or {}).get(slug, 0),
        "blueprint_published": (bp_pub or {}).get(slug, False),
        "status": doc.get("status", "diagnosed"),
        "discovered_by_id": doc.get("discovered_by_id", ""),
        "approved_by_id": doc.get("approved_by_id", ""),
        "assigned_to_id": doc.get("assigned_to_id", ""),
        "timestamps": {
            "created_at": _iso(ts.get("created_at")),
            "approved_at": _iso(ts.get("approved_at")),
            "connection_sent_at": _iso(ts.get("connection_sent_at")),
            "accepted_at": _iso(ts.get("accepted_at")),
            "smtp_fallback_at": _iso(ts.get("smtp_fallback_at")),
            "last_touch_at": _iso(ts.get("last_touch_at")),
        },
        "updated_at": _iso(doc.get("updated_at")),
    }


def _find_lead(db: Any, lead_id: str) -> dict[str, Any] | None:
    try:
        oid = ObjectId(lead_id)
        found = db["gazelead_leads"].find_one({"_id": oid})
        if found:
            return found
    except Exception:
        pass
    return db["gazelead_leads"].find_one({"_id": lead_id})


def _serialize_integrations(db: Any) -> list[dict[str, Any]]:
    providers = [
        ("linkedin_webhook", "Cloud LinkedIn Webhook Bridge", "HeyReach / Unipile / Phantombuster / n8n"),
        ("mail_syncgaze_smtp", "SyncGaze Mail SMTP Rotation", "mail.syncgaze.in"),
        ("enrichment_serpapi", "SerpAPI Live LinkedIn X-Ray", "Optional live Google X-Ray adapter"),
        ("enrichment_apollo", "Apollo.io People Search API", "Optional verified B2B contact search"),
        ("enrichment_proxycurl", "Proxycurl Profile Enrichment", "Optional direct linkedin.com/in/ enricher"),
        ("llm_gemini", "Google Gemini API Key", "LLM Fallback Tier 1"),
        ("llm_nvidia_nim", "NVIDIA NIM API Key", "LLM Fallback Tier 2"),
        ("llm_openrouter", "OpenRouter API Key", "LLM Fallback Tier 3"),
        ("llm_grok", "Grok (xAI) API Key", "LLM Fallback Tier 4"),
    ]
    out = []
    for pkey, title, desc in providers:
        doc = db["gazelead_integrations"].find_one({"provider_key": pkey}) or {}
        out.append(
            {
                "provider_key": pkey,
                "title": title,
                "description": desc,
                "configured": bool(doc.get("api_key_enc") or doc.get("endpoint_url")),
                "masked_secret": mask_secret(doc.get("api_key_enc", "")),
                "endpoint_url": doc.get("endpoint_url", ""),
                "platform": doc.get("platform", ""),
                "smtp_host": doc.get("smtp_host", "mail.syncgaze.in"),
                "smtp_port": doc.get("smtp_port", 587),
                "smtp_users": doc.get("smtp_users", ""),
                "updated_at": _iso(doc.get("updated_at")),
            }
        )
    return out


def _build_base_url(request: HttpRequest) -> str:
    return request.build_absolute_uri("/").rstrip("/")


@require_GET
def api_state(request: HttpRequest) -> JsonResponse:
    db = get_db()
    actor = get_current_actor(request, db=db)
    team = list_team_members(db)

    bp_docs = list(db["gazelead_blueprints"].find({}))
    bp_views = {b["slug"]: int(b.get("view_count", 0)) for b in bp_docs}
    bp_pub = {b["slug"]: bool(b.get("is_published", False)) for b in bp_docs}

    lead_docs = list(db["gazelead_leads"].find({}).sort("updated_at", -1))
    leads = [_serialize_lead(d, bp_views=bp_views, bp_pub=bp_pub) for d in lead_docs]

    playbooks = []
    for pb in db["gazelead_playbooks"].find({}):
        clean = dict(pb)
        clean.pop("_id", None)
        playbooks.append(clean)

    logs = []
    for lg in db["gazelead_audit_logs"].find({}).sort("timestamp", -1).limit(80):
        logs.append(
            {
                "timestamp": _iso(lg.get("timestamp")),
                "actor_name": lg.get("actor_name", ""),
                "actor_role": lg.get("actor_role", ""),
                "action": lg.get("action", ""),
                "lead_id": lg.get("lead_id", ""),
                "summary": lg.get("summary", ""),
            }
        )

    outbox = []
    for ob in db["gazelead_outbox"].find({}).sort("created_at", -1).limit(25):
        outbox.append(
            {
                "channel": ob.get("channel", ""),
                "company_name": ob.get("company_name", ""),
                "to_email": ob.get("to_email", ""),
                "from_account": ob.get("from_account", ""),
                "status": ob.get("status", ""),
                "subject": ob.get("subject", ob.get("platform", "")),
                "created_at": _iso(ob.get("created_at")),
            }
        )

    quotas = {m["user_id"]: get_rep_quota(db, m["user_id"]) for m in team}

    status_counts: dict[str, int] = {}
    pillar_counts: dict[str, int] = {k: 0 for k in PILLARS}
    for l in leads:
        st = l["status"]
        status_counts[st] = status_counts.get(st, 0) + 1
        pk = l["pillar"]
        pillar_counts[pk] = pillar_counts.get(pk, 0) + 1

    return JsonResponse(
        {
            "ok": True,
            "backend_label": get_backend_label(db),
            "actor": actor,
            "team": team,
            "leads": leads,
            "playbooks": playbooks,
            "pillars": list(PILLARS.values()),
            "case_studies": CASE_STUDIES,
            "quotas": quotas,
            "my_quota": quotas.get(actor["user_id"], get_rep_quota(db, actor["user_id"])),
            "audit_logs": logs,
            "outbox": outbox if actor.get("role") == "admin" else [],
            "integrations": _serialize_integrations(db) if actor.get("role") == "admin" else [],
            "metrics": {
                "total_leads": len(leads),
                "pending_approval": status_counts.get("pending_approval", 0),
                "approved": status_counts.get("approved", 0),
                "blueprint_views": sum(bp_views.values()),
                "status_counts": status_counts,
                "pillar_counts": pillar_counts,
            },
        }
    )


@csrf_exempt
@require_POST
def api_switch_actor(request: HttpRequest) -> JsonResponse:
    db = get_db()
    body = _json_body(request)
    user_id = (body.get("user_id") or "").strip()
    actor = set_current_actor(request, user_id, db=db)
    if not actor:
        return JsonResponse({"ok": False, "error": "Unknown team member."}, status=404)
    return JsonResponse({"ok": True, "actor": actor})


def _save_diagnosed_lead(
    db: Any,
    *,
    diag: dict[str, Any],
    actor: dict[str, Any],
    contact_email: str = "",
    linkedin_url: str = "",
) -> tuple[dict[str, Any], bool]:
    now = datetime.now(timezone.utc)
    existing = db["gazelead_leads"].find_one({"company_domain": diag["company_domain"]})
    if existing:
        update_payload = {**diag, "updated_at": now}
        if contact_email:
            update_payload["contact_email"] = contact_email
        if linkedin_url:
            update_payload["linkedin_url"] = linkedin_url
        db["gazelead_leads"].update_one(
            {"_id": existing["_id"]},
            {"$set": update_payload},
        )
        updated = db["gazelead_leads"].find_one({"_id": existing["_id"]})
        upsert_blueprint_for_lead(
            db,
            updated,
            publish=(updated.get("status") in ("approved", "connection_sent", "solution_sent", "blueprint_viewed")),
        )
        return updated, False

    doc = {
        **diag,
        "contact_email": contact_email,
        "linkedin_url": linkedin_url,
        "status": "diagnosed",
        "discovered_by_id": actor["user_id"],
        "approved_by_id": "",
        "assigned_to_id": actor["user_id"],
        "timestamps": {
            "created_at": now,
            "approved_at": None,
            "connection_sent_at": None,
            "accepted_at": None,
            "last_touch_at": now,
        },
        "created_at": now,
        "updated_at": now,
    }
    res = db["gazelead_leads"].insert_one(doc)
    doc["_id"] = res.inserted_id
    upsert_blueprint_for_lead(db, doc, publish=False)
    record_audit_log(
        db,
        actor_id=actor["user_id"],
        actor_name=actor["name"],
        actor_role=actor["role"],
        action="lead_scanned",
        lead_id=str(doc["_id"]),
        summary=f"Diagnosed {doc['company_name']} ({doc['company_domain']}) → {doc['pillar_label']} / {doc['matched_case_study_name']}.",
        metadata={"pain_score": doc["pain_score"], "pillar": doc["pillar"]},
    )
    return doc, True


@csrf_exempt
@require_POST
def api_scan(request: HttpRequest) -> JsonResponse:
    db = get_db()
    actor = get_current_actor(request, db=db)
    body = _json_body(request)

    website_url = (body.get("website_url") or body.get("company_domain") or "").strip()
    if not website_url:
        return JsonResponse({"ok": False, "error": "Please enter a company website or domain."}, status=400)

    domain = normalize_domain(website_url)
    company_name = (body.get("company_name") or "").strip() or domain.split(".")[0].replace("-", " ").title()
    contact_name = (body.get("contact_name") or "").strip() or "Operations Lead"
    contact_role = (body.get("contact_role") or "").strip() or "Founder / COO"
    contact_email = (body.get("contact_email") or "").strip()
    linkedin_url = (body.get("linkedin_url") or "").strip()
    geography = body.get("geography") if body.get("geography") in ("India", "Global") else ("India" if domain.endswith(".in") else "Global")
    industry = (body.get("industry") or "").strip() or "SME Operations"
    notes = (body.get("notes") or "").strip()
    save_to_queue = bool(body.get("save", True))

    try:
        signals = scan_website_signals(
            normalize_url(website_url),
            industry=industry,
            notes=notes,
            html_override=body.get("html_override"),
        )
    except SSRFBlockedError as exc:
        return JsonResponse({"ok": False, "error": f"Security guard blocked scan: {exc}"}, status=400)

    if not linkedin_url and signals.get("linkedin_profile_urls"):
        linkedin_url = signals["linkedin_profile_urls"][0]

    # Optional Proxycurl enrichment when configured & LinkedIn URL present
    if linkedin_url and contact_name == "Operations Lead":
        enriched = _try_proxycurl_enrich(db, linkedin_url)
        if enriched.get("contact_name"):
            contact_name = enriched["contact_name"]
        if enriched.get("contact_role"):
            contact_role = enriched["contact_role"]
        if enriched.get("company_name") and not body.get("company_name"):
            company_name = enriched["company_name"]

    diag = diagnose_company(
        company_name=company_name,
        company_domain=domain,
        website_url=normalize_url(website_url),
        contact_name=contact_name,
        contact_role=contact_role,
        geography=geography,
        industry=industry,
        signals=signals,
        notes=notes,
        db=db,
    )

    if save_to_queue:
        saved_doc, created = _save_diagnosed_lead(
            db,
            diag=diag,
            actor=actor,
            contact_email=contact_email,
            linkedin_url=linkedin_url,
        )
        return JsonResponse(
            {
                "ok": True,
                "created": created,
                "lead": _serialize_lead(saved_doc),
            }
        )

    return JsonResponse({"ok": True, "created": False, "preview": diag})


@csrf_exempt
@require_POST
def api_discover(request: HttpRequest) -> JsonResponse:
    db = get_db()
    actor = get_current_actor(request, db=db)
    body = _json_body(request)

    raw_batch = (body.get("batch_text") or "").strip()
    if raw_batch:
        parsed_items = parse_batch_import(raw_batch)
        imported = []
        skipped = []
        for item in parsed_items[:25]:
            try:
                target_url = item.get("website_url") or f"https://{item['company_domain']}"
                signals = scan_website_signals(
                    target_url,
                    industry=item.get("industry", ""),
                    notes=item.get("notes", ""),
                    timeout=4,
                )
            except SSRFBlockedError as exc:
                skipped.append({"domain": item.get("company_domain"), "reason": str(exc)})
                continue

            diag = diagnose_company(
                company_name=item["company_name"],
                company_domain=item["company_domain"],
                website_url=item["website_url"] or f"https://{item['company_domain']}",
                contact_name=item["contact_name"],
                contact_role=item["contact_role"],
                geography=item["geography"],
                industry=item["industry"],
                signals=signals,
                notes=item.get("notes", ""),
                db=db,
            )
            doc, created = _save_diagnosed_lead(
                db,
                diag=diag,
                actor=actor,
                contact_email=item.get("contact_email", ""),
                linkedin_url=item.get("linkedin_url", ""),
            )
            imported.append({"id": str(doc["_id"]), "company_name": doc["company_name"], "created": created})
        return JsonResponse({"ok": True, "mode": "batch_import", "imported": imported, "skipped": skipped})

    result = discover_leads(
        geography=body.get("geography", "Both"),
        industry=body.get("industry", ""),
        pillar_filter=body.get("pillar", ""),
        query_keyword=body.get("keyword", ""),
        discovery_mode=body.get("discovery_mode", "live_web"),
        db=db,
    )
    return JsonResponse({"ok": True, "mode": "discovery", **result})


@csrf_exempt
@require_POST
def api_update_copy(request: HttpRequest, lead_id: str) -> JsonResponse:
    db = get_db()
    actor = get_current_actor(request, db=db)
    lead = _find_lead(db, lead_id)
    if not lead:
        return JsonResponse({"ok": False, "error": "Lead not found."}, status=404)

    body = _json_body(request)
    connection_note = body.get("connection_note", lead.get("connection_note", ""))
    solution_dm = body.get("solution_dm", lead.get("solution_dm", ""))
    followup_dm = body.get("followup_dm", lead.get("followup_dm", ""))

    if body.get("auto_rewrite"):
        connection_note = rewrite_engineering_tone(connection_note, max_chars=278)
        solution_dm = rewrite_engineering_tone(solution_dm)
        followup_dm = rewrite_engineering_tone(followup_dm)

    lint_report = lint_sequence(connection_note, solution_dm, followup_dm)
    now = datetime.now(timezone.utc)
    update_set: dict[str, Any] = {
        "connection_note": connection_note,
        "solution_dm": solution_dm,
        "followup_dm": followup_dm,
        "lint_report": lint_report,
        "updated_at": now,
    }
    for contact_field in ("contact_name", "contact_role", "contact_email", "linkedin_url"):
        if contact_field in body:
            update_set[contact_field] = str(body.get(contact_field) or "").strip()[:300]

    if not lint_report["passed"] and lead.get("status") in ("pending_approval", "approved"):
        update_set["status"] = "diagnosed"

    db["gazelead_leads"].update_one({"_id": lead["_id"]}, {"$set": update_set})
    updated = db["gazelead_leads"].find_one({"_id": lead["_id"]})

    record_audit_log(
        db,
        actor_id=actor["user_id"],
        actor_name=actor["name"],
        actor_role=actor["role"],
        action="lint_blocked" if not lint_report["passed"] else "draft_edited",
        lead_id=str(lead["_id"]),
        summary=(
            f"Anti-Hype Linter blocked edit on {lead['company_name']}: {', '.join(lint_report['flagged_phrases'] or ['length limit'])}"
            if not lint_report["passed"]
            else f"Updated & lint-verified outreach draft for {lead['company_name']}."
        ),
        metadata={"lint_passed": lint_report["passed"], "auto_rewrite": bool(body.get("auto_rewrite"))},
    )
    return JsonResponse({"ok": True, "lead": _serialize_lead(updated), "lint_report": lint_report})


@csrf_exempt
@require_POST
def api_submit_approval(request: HttpRequest, lead_id: str) -> JsonResponse:
    db = get_db()
    actor = get_current_actor(request, db=db)
    lead = _find_lead(db, lead_id)
    if not lead:
        return JsonResponse({"ok": False, "error": "Lead not found."}, status=404)

    lint_report = lint_sequence(
        lead.get("connection_note", ""),
        lead.get("solution_dm", ""),
        lead.get("followup_dm", ""),
    )
    if not lint_report["passed"]:
        record_audit_log(
            db,
            actor_id=actor["user_id"],
            actor_name=actor["name"],
            actor_role=actor["role"],
            action="lint_blocked",
            lead_id=str(lead["_id"]),
            summary=f"Blocked approval submission for {lead['company_name']} due to Anti-Hype Linter failure.",
        )
        return JsonResponse(
            {
                "ok": False,
                "error": "Anti-Hype Linter must pass before submitting for approval.",
                "lint_report": lint_report,
            },
            status=400,
        )

    now = datetime.now(timezone.utc)
    db["gazelead_leads"].update_one(
        {"_id": lead["_id"]},
        {"$set": {"status": "pending_approval", "lint_report": lint_report, "updated_at": now}},
    )
    updated = db["gazelead_leads"].find_one({"_id": lead["_id"]})
    record_audit_log(
        db,
        actor_id=actor["user_id"],
        actor_name=actor["name"],
        actor_role=actor["role"],
        action="submitted_for_approval",
        lead_id=str(lead["_id"]),
        summary=f"{actor['name']} submitted {lead['company_name']} for Leadership approval.",
    )
    return JsonResponse({"ok": True, "lead": _serialize_lead(updated)})


@csrf_exempt
@require_POST
@require_role("admin")
def api_approve_lead(request: HttpRequest, lead_id: str) -> JsonResponse:
    db = get_db()
    actor = request.gazelead_actor  # type: ignore[attr-defined]
    lead = _find_lead(db, lead_id)
    if not lead:
        return JsonResponse({"ok": False, "error": "Lead not found."}, status=404)

    lint_report = lint_sequence(
        lead.get("connection_note", ""),
        lead.get("solution_dm", ""),
        lead.get("followup_dm", ""),
    )
    if not lint_report["passed"]:
        return JsonResponse(
            {
                "ok": False,
                "error": "Cannot approve lead while Anti-Hype Linter fails.",
                "lint_report": lint_report,
            },
            status=400,
        )

    body = _json_body(request)
    assignee = (body.get("assigned_to_id") or lead.get("assigned_to_id") or actor["user_id"]).strip()
    now = datetime.now(timezone.utc)
    db["gazelead_leads"].update_one(
        {"_id": lead["_id"]},
        {
            "$set": {
                "status": "approved",
                "approved_by_id": actor["user_id"],
                "assigned_to_id": assignee,
                "lint_report": lint_report,
                "timestamps.approved_at": now,
                "updated_at": now,
            }
        },
    )
    updated = db["gazelead_leads"].find_one({"_id": lead["_id"]})
    bp = upsert_blueprint_for_lead(db, updated, publish=True)
    record_audit_log(
        db,
        actor_id=actor["user_id"],
        actor_name=actor["name"],
        actor_role=actor["role"],
        action="lead_approved",
        lead_id=str(lead["_id"]),
        summary=f"Approved {lead['company_name']}, published /blueprint/{bp['slug']}/, assigned to {assignee}.",
        metadata={"assigned_to_id": assignee, "blueprint_slug": bp["slug"]},
    )
    return JsonResponse({"ok": True, "lead": _serialize_lead(updated), "blueprint_slug": bp["slug"]})


@csrf_exempt
@require_POST
@require_role("admin")
def api_bulk_approve(request: HttpRequest) -> JsonResponse:
    db = get_db()
    actor = request.gazelead_actor  # type: ignore[attr-defined]
    body = _json_body(request)
    lead_ids = body.get("lead_ids") or []
    assignee = (body.get("assigned_to_id") or "").strip()

    approved = []
    blocked = []
    now = datetime.now(timezone.utc)
    for lid in lead_ids:
        lead = _find_lead(db, str(lid))
        if not lead:
            continue
        lint_rep = lint_sequence(lead.get("connection_note", ""), lead.get("solution_dm", ""), lead.get("followup_dm", ""))
        if not lint_rep["passed"]:
            blocked.append({"id": str(lead["_id"]), "company_name": lead["company_name"], "reason": "lint_failed"})
            continue
        target_assignee = assignee or lead.get("assigned_to_id") or actor["user_id"]
        db["gazelead_leads"].update_one(
            {"_id": lead["_id"]},
            {
                "$set": {
                    "status": "approved",
                    "approved_by_id": actor["user_id"],
                    "assigned_to_id": target_assignee,
                    "lint_report": lint_rep,
                    "timestamps.approved_at": now,
                    "updated_at": now,
                }
            },
        )
        updated = db["gazelead_leads"].find_one({"_id": lead["_id"]})
        upsert_blueprint_for_lead(db, updated, publish=True)
        approved.append(lead["company_name"])

    if approved:
        record_audit_log(
            db,
            actor_id=actor["user_id"],
            actor_name=actor["name"],
            actor_role=actor["role"],
            action="lead_approved",
            summary=f"Bulk approved {len(approved)} leads: {', '.join(approved[:4])}.",
        )
    return JsonResponse({"ok": True, "approved": approved, "blocked": blocked})


@csrf_exempt
@require_POST
def api_update_status(request: HttpRequest, lead_id: str) -> JsonResponse:
    db = get_db()
    actor = get_current_actor(request, db=db)
    lead = _find_lead(db, lead_id)
    if not lead:
        return JsonResponse({"ok": False, "error": "Lead not found."}, status=404)

    body = _json_body(request)
    new_status = (body.get("status") or "").strip()
    allowed = {
        "diagnosed",
        "pending_approval",
        "accepted",
        "replied",
        "discovery_booked",
        "archived",
    }
    if actor.get("role") == "admin":
        allowed.update({"approved", "connection_sent", "solution_sent", "blueprint_viewed"})
    if new_status not in allowed:
        return JsonResponse(
            {"ok": False, "error": f"Status '{new_status}' not allowed for role '{actor['role']}'."},
            status=403,
        )

    now = datetime.now(timezone.utc)
    update_set: dict[str, Any] = {"status": new_status, "updated_at": now}
    if new_status == "accepted":
        update_set["timestamps.accepted_at"] = now
    db["gazelead_leads"].update_one({"_id": lead["_id"]}, {"$set": update_set})
    updated = db["gazelead_leads"].find_one({"_id": lead["_id"]})
    record_audit_log(
        db,
        actor_id=actor["user_id"],
        actor_name=actor["name"],
        actor_role=actor["role"],
        action="status_updated",
        lead_id=str(lead["_id"]),
        summary=f"Moved {lead['company_name']} to '{new_status}'.",
    )
    return JsonResponse({"ok": True, "lead": _serialize_lead(updated)})


@csrf_exempt
@require_POST
def api_dispatch(request: HttpRequest, lead_id: str) -> JsonResponse:
    db = get_db()
    actor = get_current_actor(request, db=db)
    lead = _find_lead(db, lead_id)
    if not lead:
        return JsonResponse({"ok": False, "error": "Lead not found."}, status=404)

    if lead.get("status") not in (
        "approved",
        "connection_sent",
        "accepted",
        "solution_sent",
        "blueprint_viewed",
        "replied",
    ):
        return JsonResponse(
            {"ok": False, "error": "Lead must be approved by Leadership before dispatch."},
            status=400,
        )

    body = _json_body(request)
    mode = (body.get("mode") or "copilot_connection").strip()
    result = dispatch_lead(
        db,
        lead=lead,
        actor=actor,
        mode=mode,
        base_url=_build_base_url(request),
    )
    status_code = int(result.pop("status_code", 200 if result.get("ok") else 400))
    if result.get("ok"):
        refreshed = _find_lead(db, lead_id)
        if refreshed:
            result["lead"] = _serialize_lead(refreshed)
    return JsonResponse(result, status=status_code)


@csrf_exempt
@require_POST
@require_role("admin")
def api_create_playbook(request: HttpRequest) -> JsonResponse:
    db = get_db()
    actor = request.gazelead_actor  # type: ignore[attr-defined]
    body = _json_body(request)
    title = (body.get("title") or "").strip()
    if not title:
        return JsonResponse({"ok": False, "error": "Playbook title is required."}, status=400)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48]
    doc = {
        "slug": slug,
        "title": title[:120],
        "geography": body.get("geography") if body.get("geography") in ("India", "Global", "Both") else "Both",
        "industry": (body.get("industry") or "SME Operations").strip()[:80],
        "pillar": body.get("pillar") if body.get("pillar") in PILLARS else "web_apps",
        "target_titles": [t.strip() for t in str(body.get("target_titles", "Founder, COO")).split(",") if t.strip()],
        "xray_query_template": (body.get("xray_query_template") or "").strip()[:500],
        "pain_hypothesis": (body.get("pain_hypothesis") or "").strip()[:600],
        "solution_template": (body.get("solution_template") or "").strip()[:600],
        "default_case_study": body.get("default_case_study") if body.get("default_case_study") in CASE_STUDIES else "syncgaze_workspace",
    }
    db["gazelead_playbooks"].update_one({"slug": slug}, {"$set": doc}, upsert=True)
    record_audit_log(
        db,
        actor_id=actor["user_id"],
        actor_name=actor["name"],
        actor_role=actor["role"],
        action="playbook_saved",
        summary=f"Saved vertical playbook '{doc['title']}' ({doc['geography']}).",
    )
    return JsonResponse({"ok": True, "playbook": doc})


@csrf_exempt
@require_http_methods(["GET", "POST"])
@require_role("admin")
def api_integrations(request: HttpRequest) -> JsonResponse:
    db = get_db()
    actor = request.gazelead_actor  # type: ignore[attr-defined]
    if request.method == "GET":
        return JsonResponse({"ok": True, "integrations": _serialize_integrations(db)})

    body = _json_body(request)
    pkey = (body.get("provider_key") or "").strip()
    if not pkey:
        return JsonResponse({"ok": False, "error": "provider_key is required."}, status=400)

    now = datetime.now(timezone.utc)
    update_doc: dict[str, Any] = {"provider_key": pkey, "updated_at": now, "updated_by": actor["user_id"]}
    if "endpoint_url" in body:
        update_doc["endpoint_url"] = (body.get("endpoint_url") or "").strip()[:500]
    if "platform" in body:
        update_doc["platform"] = (body.get("platform") or "").strip()[:100]
    if "smtp_host" in body:
        update_doc["smtp_host"] = (body.get("smtp_host") or "mail.syncgaze.in").strip()[:160]
    if "smtp_port" in body:
        update_doc["smtp_port"] = int(body.get("smtp_port") or 587)
    if "smtp_users" in body:
        update_doc["smtp_users"] = (body.get("smtp_users") or "").strip()[:400]
    raw_secret = (body.get("api_key") or "").strip()
    if raw_secret:
        update_doc["api_key_enc"] = encrypt_secret(raw_secret)

    db["gazelead_integrations"].update_one({"provider_key": pkey}, {"$set": update_doc}, upsert=True)
    record_audit_log(
        db,
        actor_id=actor["user_id"],
        actor_name=actor["name"],
        actor_role=actor["role"],
        action="integration_updated",
        summary=f"Updated AES-256-GCM integration config for '{pkey}'.",
    )
    return JsonResponse({"ok": True, "integrations": _serialize_integrations(db)})


@csrf_exempt
@require_POST
@require_role("admin")
def api_run_fallback_job(request: HttpRequest) -> JsonResponse:
    db = get_db()
    result = run_five_day_smtp_fallback(db, base_url=_build_base_url(request))
    return JsonResponse({"ok": True, **result})


@csrf_exempt
@require_POST
@require_role("admin")
def api_run_daily_batch_job(request: HttpRequest) -> JsonResponse:
    db = get_db()
    result = assign_daily_rep_batches(db)
    return JsonResponse({"ok": True, **result})


@csrf_exempt
@require_POST
def api_inbound_linkedin_webhook(request: HttpRequest) -> JsonResponse:
    """HMAC-SHA256 verified inbound webhook callback for HeyReach / Unipile / Phantombuster."""
    db = get_db()
    sig = request.headers.get("X-SyncGaze-Signature", "")
    if not verify_webhook_signature(db, request.body, sig):
        return JsonResponse({"ok": False, "error": "Invalid HMAC-SHA256 webhook signature."}, status=401)

    body = _json_body(request)
    event = (body.get("event") or "").strip()
    lead_id = (body.get("lead_id") or "").strip()
    domain = normalize_domain(body.get("company_domain") or "")

    lead = _find_lead(db, lead_id) if lead_id else None
    if not lead and domain:
        lead = db["gazelead_leads"].find_one({"company_domain": domain})
    if not lead:
        return JsonResponse({"ok": False, "error": "Lead not found."}, status=404)

    status_map = {
        "invite_accepted": "accepted",
        "message_replied": "replied",
        "discovery_booked": "discovery_booked",
    }
    new_status = status_map.get(event)
    if not new_status:
        return JsonResponse({"ok": False, "error": f"Unsupported webhook event: '{event}'."}, status=400)

    now = datetime.now(timezone.utc)
    update_set: dict[str, Any] = {"status": new_status, "updated_at": now}
    if event == "invite_accepted":
        update_set["timestamps.accepted_at"] = now
    db["gazelead_leads"].update_one({"_id": lead["_id"]}, {"$set": update_set})
    record_audit_log(
        db,
        actor_id="system",
        actor_name="Webhook Bridge",
        actor_role="system",
        action=event,
        lead_id=str(lead["_id"]),
        summary=f"Inbound webhook updated {lead['company_name']} → '{new_status}'.",
    )
    return JsonResponse({"ok": True, "lead_id": str(lead["_id"]), "new_status": new_status})


@csrf_exempt
@require_http_methods(["GET", "OPTIONS"])
def api_extension_team(request: HttpRequest) -> HttpResponse:
    if request.method == "OPTIONS":
        return _with_extension_cors(HttpResponse(status=204))
    db = get_db()
    team = [
        {"user_id": m["user_id"], "name": m["name"], "role": m["role"], "title": m["title"]}
        for m in list_team_members(db)
    ]
    return _with_extension_cors(JsonResponse({"ok": True, "team": team}))


@csrf_exempt
@require_http_methods(["GET", "OPTIONS"])
def api_extension_match(request: HttpRequest) -> HttpResponse:
    """Match an active linkedin.com/in/* URL from the Chrome Companion Extension."""
    if request.method == "OPTIONS":
        return _with_extension_cors(HttpResponse(status=204))
    db = get_db()
    target_url = (request.GET.get("url") or "").strip().lower().rstrip("/")
    if not target_url:
        return _with_extension_cors(JsonResponse({"ok": False, "error": "Missing url query parameter."}, status=400))

    slug = target_url.split("/in/")[-1].split("?")[0].strip("/") if "/in/" in target_url else target_url
    match = None
    for doc in db["gazelead_leads"].find({}):
        stored = (doc.get("linkedin_url") or "").lower().rstrip("/")
        if stored and (stored == target_url or (slug and slug in stored)):
            match = doc
            break
    if not match:
        return _with_extension_cors(JsonResponse({"ok": True, "matched": False, "lead": None}))

    base_url = _build_base_url(request)
    return _with_extension_cors(
        JsonResponse(
            {
                "ok": True,
                "matched": True,
                "lead": _serialize_lead(match),
                "blueprint_url": f"{base_url}/blueprint/{match.get('blueprint_slug', '')}/",
            }
        )
    )


@csrf_exempt
@require_http_methods(["POST", "OPTIONS"])
def api_extension_mark_sent(request: HttpRequest) -> HttpResponse:
    """Record 1-click Chrome Companion send and consume daily IST quota safely."""
    if request.method == "OPTIONS":
        return _with_extension_cors(HttpResponse(status=204))
    db = get_db()
    actor = get_current_actor(request, db=db)
    body = _json_body(request)
    lead_id = (body.get("lead_id") or "").strip()
    kind = body.get("kind", "connection")
    lead = _find_lead(db, lead_id)
    if not lead:
        return _with_extension_cors(JsonResponse({"ok": False, "error": "Lead not found."}, status=404))
    mode = "extension_connection" if kind == "connection" else "extension_dm"
    res = dispatch_lead(db, lead=lead, actor=actor, mode=mode, base_url=_build_base_url(request))
    code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return _with_extension_cors(JsonResponse(res, status=code))


@csrf_exempt
@require_http_methods(["POST", "OPTIONS"])
def api_extension_quick_scan(request: HttpRequest) -> HttpResponse:
    """Quick-diagnose a company domain directly from an unmatched linkedin.com/in/* profile."""
    if request.method == "OPTIONS":
        return _with_extension_cors(HttpResponse(status=204))
    return _with_extension_cors(api_scan(request))


@require_GET
def api_extension_zip(request: HttpRequest) -> HttpResponse:
    """Serve the Manifest V3 Chrome Companion Extension pre-configured with this server URL."""
    ext_dir = Path(settings.CHROME_EXTENSION_DIR)
    base_url = _build_base_url(request)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(ext_dir.iterdir()):
            if not file_path.is_file():
                continue
            content = file_path.read_text(encoding="utf-8")
            content = content.replace("__GAZELEAD_BASE_URL__", base_url)
            zf.writestr(file_path.name, content)
    buf.seek(0)
    response = HttpResponse(buf.getvalue(), content_type="application/zip")
    response["Content-Disposition"] = 'attachment; filename="syncgaze-gazelead-chrome-extension.zip"'
    return response
