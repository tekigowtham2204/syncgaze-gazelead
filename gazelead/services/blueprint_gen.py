"""1-Page personalized Solution Architecture Blueprint generator & live view tracker."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import re
from typing import Any

from gazelead.auth_bridge import record_audit_log
from gazelead.catalog import CASE_STUDIES, PILLARS


def generate_blueprint_slug(company_name: str, company_domain: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (company_name or company_domain).lower()).strip("-")[:28]
    digest = hashlib.sha256((company_domain or company_name).encode("utf-8")).hexdigest()[:4]
    return f"{base or 'syncgaze-blueprint'}-{digest}"


def upsert_blueprint_for_lead(
    db: Any,
    lead_doc: dict[str, Any],
    *,
    publish: bool = True,
) -> dict[str, Any]:
    """Create or update the public 1-page architecture note for a lead."""
    now = datetime.now(timezone.utc)
    slug = lead_doc.get("blueprint_slug") or generate_blueprint_slug(
        lead_doc.get("company_name", ""), lead_doc.get("company_domain", "")
    )
    if not re.search(r"-[0-9a-f]{4}$", slug):
        slug = generate_blueprint_slug(
            lead_doc.get("company_name", ""), lead_doc.get("company_domain", "")
        )

    pillar_key = lead_doc.get("pillar", "web_apps")
    pillar_meta = PILLARS.get(pillar_key, PILLARS["web_apps"])
    cs_key = lead_doc.get("matched_case_study", "syncgaze_workspace")
    case_study = CASE_STUDIES.get(cs_key, CASE_STUDIES["syncgaze_workspace"])

    existing = db["gazelead_blueprints"].find_one({"slug": slug})
    payload = {
        "slug": slug,
        "lead_id": str(lead_doc.get("_id", "")),
        "company_name": lead_doc.get("company_name", ""),
        "company_domain": lead_doc.get("company_domain", ""),
        "contact_name": lead_doc.get("contact_name", ""),
        "contact_role": lead_doc.get("contact_role", ""),
        "industry": lead_doc.get("industry", ""),
        "pillar": pillar_key,
        "pillar_label": pillar_meta["label"],
        "detected_symptom": lead_doc.get("detected_symptom", ""),
        "bottleneck_summary": lead_doc.get("operational_bottleneck", ""),
        "architecture_diagram_steps": lead_doc.get("proposed_architecture", []),
        "case_study_proof": case_study,
        "is_published": bool(publish),
        "updated_at": now,
    }
    if existing:
        db["gazelead_blueprints"].update_one({"slug": slug}, {"$set": payload})
    else:
        payload["view_count"] = 0
        payload["first_viewed_at"] = None
        payload["last_viewed_at"] = None
        payload["created_at"] = now
        db["gazelead_blueprints"].insert_one(payload)

    if lead_doc.get("_id") is not None:
        db["gazelead_leads"].update_one(
            {"_id": lead_doc["_id"]},
            {"$set": {"blueprint_slug": slug, "updated_at": now}},
        )

    return db["gazelead_blueprints"].find_one({"slug": slug}) or payload


def record_blueprint_view(
    db: Any,
    slug: str,
    *,
    user_agent: str = "",
) -> dict[str, Any] | None:
    """Increment blueprint view counter, advance lead status & log audit trail."""
    bp = db["gazelead_blueprints"].find_one({"slug": slug, "is_published": True})
    if not bp:
        return None

    now = datetime.now(timezone.utc)
    update_fields: dict[str, Any] = {"last_viewed_at": now}
    if not bp.get("first_viewed_at"):
        update_fields["first_viewed_at"] = now

    db["gazelead_blueprints"].update_one(
        {"slug": slug},
        {"$inc": {"view_count": 1}, "$set": update_fields},
    )
    updated_bp = db["gazelead_blueprints"].find_one({"slug": slug})

    # Advance lead status to `blueprint_viewed` when earlier in funnel.
    lead_domain = bp.get("company_domain")
    lead = db["gazelead_leads"].find_one({"blueprint_slug": slug}) or (
        db["gazelead_leads"].find_one({"company_domain": lead_domain}) if lead_domain else None
    )
    if lead:
        if lead.get("status") in ("approved", "connection_sent", "accepted", "solution_sent", "diagnosed", "pending_approval"):
            db["gazelead_leads"].update_one(
                {"_id": lead["_id"]},
                {"$set": {"status": "blueprint_viewed", "updated_at": now}},
            )
        record_audit_log(
            db,
            actor_id="system",
            actor_name="Blueprint Tracker",
            actor_role="system",
            action="blueprint_viewed",
            lead_id=str(lead["_id"]),
            summary=f"{bp.get('company_name')} viewed /blueprint/{slug}/ (view #{updated_bp.get('view_count', 1)}).",
            metadata={"slug": slug, "view_count": updated_bp.get("view_count", 1), "ua": user_agent[:120]},
        )

    return updated_bp
