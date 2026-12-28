"""4-Pillar Problem Classifier, SyncGaze Proof Matcher & Solution Copy Composer."""
from __future__ import annotations

import re
from typing import Any

from gazelead.catalog import CASE_STUDIES, PILLARS
from gazelead.services.linter import lint_sequence, rewrite_engineering_tone
from gazelead.services.llm_chain import generate_with_fallback
from gazelead.services.scanner import normalize_domain, normalize_url


def _slugify_part(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return cleaned[:24] or "client"


def _first_name(contact_name: str) -> str:
    parts = (contact_name or "").strip().split()
    return parts[0] if parts else "there"


def classify_pillar_and_proof(
    *,
    industry: str,
    signals: dict[str, Any],
    notes: str = "",
) -> tuple[str, str, int]:
    """Return (pillar_key, case_study_key, pain_score) using deterministic weighted scoring."""
    ind = f"{industry} {notes}".lower()
    scores = {
        "web_apps": 18,
        "mobile_desktop_apps": 10,
        "ai_agents": 10,
        "automations": 12,
    }

    if signals.get("has_static_form") and not signals.get("has_booking_lock"):
        scores["web_apps"] += 26
    if not signals.get("has_portal"):
        scores["web_apps"] += 18
    if any(k in ind for k in ("rental", "fleet", "campus", "university", "education", "exam", "policy", "saas catalog")):
        scores["web_apps"] += 22

    play = signals.get("play_store_app")
    if isinstance(play, dict) and play.get("rating") is not None and float(play["rating"]) < 3.6:
        scores["mobile_desktop_apps"] += 48
    if any(k in ind for k in ("field", "insurance", "nbfc", "ev", "charging", "hardware", "iot", "desktop", "driver")):
        scores["mobile_desktop_apps"] += 38
    if not play and any(k in ind for k in ("field", "insurance", "fleet", "ev")):
        scores["mobile_desktop_apps"] += 18

    if (signals.get("has_faq_heavy") or signals.get("has_portal")) and not signals.get("has_ai_chat"):
        scores["ai_agents"] += 34
    if any("support" in r.lower() for r in signals.get("hiring_manual_roles", [])):
        scores["ai_agents"] += 32
    if any(k in ind for k in ("saas", "support", "helpdesk", "b2b tech", "software", "inbox", "ai")):
        scores["ai_agents"] += 26

    if signals.get("raw_whatsapp_link"):
        scores["automations"] += 24
    if signals.get("has_pdf_excel_workflows"):
        scores["automations"] += 24
    if any("mis" in r.lower() or "data entry" in r.lower() for r in signals.get("hiring_manual_roles", [])):
        scores["automations"] += 26
    if any(k in ind for k in ("wholesale", "distributor", "d2c", "invoice", "ocr", "renewal", "whatsapp")):
        scores["automations"] += 30

    # Ensure crisp primary selection when SaaS/Distribution/EV/Insurance signals dominate.
    if isinstance(play, dict) and play.get("rating") is not None and float(play["rating"]) < 3.6:
        pillar = "mobile_desktop_apps"
    elif any(k in ind for k in ("saas", "support")) and not signals.get("has_ai_chat"):
        pillar = "ai_agents"
    elif any(k in ind for k in ("wholesale", "distributor", "d2c", "ocr")) and signals.get("raw_whatsapp_link"):
        pillar = "automations"
    else:
        pillar = max(scores, key=lambda k: scores[k])

    pain_score = min(98, max(58, scores[pillar]))

    # Pick exact SyncGaze production proof matching pillar + vertical.
    if pillar == "web_apps":
        if any(k in ind for k in ("rental", "fleet", "vehicle", "car", "equipment")):
            proof = "pj_car_rentals"
        elif any(k in ind for k in ("edu", "college", "campus", "university", "exam", "coaching")):
            proof = "spirit_org"
        elif any(k in ind for k in ("policy", "foundation", "media", "association")):
            proof = "kollati_group"
        elif any(k in ind for k in ("catalog", "showroom", "video", "marketplace")):
            proof = "software_showroom"
        else:
            proof = "syncgaze_workspace"
    elif pillar == "mobile_desktop_apps":
        if any(k in ind for k in ("ev", "charging", "hardware", "iot", "desktop", "webrtc", "remote")):
            proof = "syncgaze_connect"
        else:
            proof = "bimasaarthi"
    elif pillar == "ai_agents":
        proof = "syncgaze_mcp"
    else:
        if any(k in ind for k in ("insurance", "policy", "renewal", "lic")):
            proof = "bimasaarthi"
        else:
            proof = "spliqo"

    return pillar, proof, pain_score


def _build_symptom_and_architecture(
    company_name: str,
    industry: str,
    signals: dict[str, Any],
    pillar: str,
    case_study: dict[str, Any],
) -> tuple[str, str, list[dict[str, str]]]:
    play = signals.get("play_store_app")
    manual_roles = signals.get("hiring_manual_roles") or []

    if pillar == "web_apps":
        if case_study["key"] == "pj_car_rentals":
            symptom = "Booking and availability enquiries route through a static contact form / manual WhatsApp check without live slot locks."
            bottleneck = "Teams end up manually verifying availability, risking double-bookings and delayed KYC document collection."
            steps = [
                {"step": "1. Trigger / Input", "title": "Self-Serve Slot Request", "detail": "Live inventory calendar with 15-min soft-lock holds prevents duplicate enquiries."},
                {"step": "2. Core Engine", "title": "KYC & Payment Workflow", "detail": "Admin approval queue, automated 90-day ID cleanup, and advance checkout verification."},
                {"step": "3. Output & Audit", "title": "RBAC Operations Ledger", "detail": "2FA/Passkey-protected dashboard with complete booking & staff action history."},
            ]
        elif case_study["key"] == "spirit_org":
            symptom = "Registrations, attendance, and coordination span disconnected forms, sheets, and manual follow-ups."
            bottleneck = "Staff spend hours reconciling sign-ups, attendance logs, and certificates across separate tools."
            steps = [
                {"step": "1. Trigger / Input", "title": "Unified Intake Portal", "detail": "Single branded registration & payment flow across all programs and cohorts."},
                {"step": "2. Core Engine", "title": "GPS + QR & Role Engine", "detail": "5-role RBAC dashboard with verified attendance scanning and DPDP-aligned controls."},
                {"step": "3. Output & Audit", "title": "Automated Fulfillment", "detail": "Instant certificates, live cohort analytics, and audit-safe activity records."},
            ]
        else:
            symptom = (
                f"Operations depend on static forms/spreadsheets"
                + (f" and hiring for {', '.join(manual_roles[:2])}" if manual_roles else "")
                + " without a unified internal portal."
            )
            bottleneck = "Status tracking, approvals, and client records fragment across chats and Excel sheets, dropping handoffs."
            steps = [
                {"step": "1. Trigger / Input", "title": "Structured Ops Capture", "detail": "Replace scattered forms & sheets with validated role-scoped intake."},
                {"step": "2. Core Engine", "title": "SLA & Approval Workflows", "detail": "Automated task routing, overdue tracking, and scheduled reminders."},
                {"step": "3. Output & Audit", "title": "Live Executive Ledger", "detail": "Centralized history, RBAC permissions, exports, and tamper-evident audit logs."},
            ]
    elif pillar == "mobile_desktop_apps":
        if isinstance(play, dict) and play.get("rating") is not None:
            issues = ", ".join(play.get("issues") or ["reliability friction"])
            symptom = f"Android app sits at {play['rating']}★ with recurring friction around {issues}."
        else:
            symptom = "Field teams rely on web-only workflows or manual trackers where patchy connectivity interrupts updates."
        bottleneck = "Dropped mobile signals cause lost visit logs, repeated logins, and delayed backend reconciliation."
        steps = [
            {"step": "1. Trigger / Input", "title": "Offline-First Field Client", "detail": "Flutter (Android/iOS) or Qt6 desktop client caches records securely on-device."},
            {"step": "2. Core Engine", "title": "Reconnect Sync & Alerts", "detail": "Conflict-safe background sync plus automated WhatsApp/push triggers when online."},
            {"step": "3. Output & Audit", "title": "Unified Ops Console", "detail": "Encrypted central store with role-based field visibility and audit history."},
        ]
    elif pillar == "ai_agents":
        symptom = (
            "Help docs/FAQs rely on static pages and email tickets"
            + (f" alongside hiring for {manual_roles[0]}" if manual_roles else "")
            + " with no grounded AI triage."
        )
        bottleneck = "Repetitive product questions and inbox threads consume senior team hours before reaching the right owner."
        steps = [
            {"step": "1. Trigger / Input", "title": "Docs & Inbox Grounding", "detail": "Connect approved knowledge base, FAQs, and email threads via standardized MCP."},
            {"step": "2. Core Engine", "title": "Multi-LLM Action Agent", "detail": "Gemini → NIM → OpenRouter → Grok fallback chain with permission checks."},
            {"step": "3. Output & Audit", "title": "Human Handoff & Log", "detail": "Auto-drafts answers, flags edge cases to staff, and logs every executed action."},
        ]
    else:
        wa_note = "raw wa.me links" if signals.get("raw_whatsapp_link") else "manual messaging"
        symptom = f"Order/client intake mixes {wa_note} with downloadable PDF/Excel documents that staff re-type manually."
        bottleneck = "Every volume spike creates copy-paste backlogs, missed renewal/order nudges, and payment mismatch errors."
        steps = [
            {"step": "1. Trigger / Input", "title": "OCR & File Ingestion", "detail": "Auto-parse incoming PDFs, Excel sheets, and receipts directly into structured records."},
            {"step": "2. Core Engine", "title": "Scheduled Event Engine", "detail": "APScheduler jobs + WhatsApp Cloud API approved templates send timely nudges."},
            {"step": "3. Output & Audit", "title": "Webhook Reconciliation", "detail": "Signature-verified payment & delivery status callbacks with zero re-entry."},
        ]

    return symptom, bottleneck, steps


def _deterministic_copy(
    *,
    company_name: str,
    contact_name: str,
    pillar: str,
    signals: dict[str, Any],
    case_study: dict[str, Any],
    symptom: str,
) -> dict[str, str]:
    first = _first_name(contact_name)
    proof_name = case_study["name"]

    if pillar == "web_apps":
        if case_study["key"] == "pj_car_rentals":
            note = (
                f"Hi {first} — noticed {company_name}'s booking enquiries route through a static form rather than live slot holds. "
                f"Curious how your ops team prevents double-bookings on peak days?"
            )
            dm = (
                f"Thanks for connecting, {first}. Looked at {company_name}'s enquiry flow — static requests usually mean manual availability checks and delayed ID verification.\n\n"
                f"We solved that exact loop in {proof_name} with a 15-min soft-lock booking engine, automated 90-day doc expiry, and Razorpay advance holds.\n\n"
                f"Mapped a 3-step architecture diagram showing how that pattern fits {company_name}. Happy to share the link if useful."
            )
        else:
            note = (
                f"Hi {first} — saw {company_name} handles key ops through forms/sheets rather than a unified portal. "
                f"How does your team keep approvals and audit history clean when volume rises?"
            )
            dm = (
                f"Thanks for connecting, {first}. {symptom}\n\n"
                f"We replaced that exact spreadsheet loop in {proof_name} with a role-based Django dashboard, SLA task triggers, and an append-only audit ledger.\n\n"
                f"Sketched a concise 1-page architecture blueprint showing how the same setup maps onto {company_name}. Happy to send it over if helpful."
            )
    elif pillar == "mobile_desktop_apps":
        play = signals.get("play_store_app")
        if isinstance(play, dict) and play.get("rating") is not None:
            note = (
                f"Hi {first} — noticed {company_name}'s Android app ({play['rating']}★) gets friction mentions around offline sync/login. "
                f"Are your field teams falling back to manual logs when signal drops?"
            )
        else:
            note = (
                f"Hi {first} — saw {company_name}'s field operations run without an offline-first mobile app. "
                f"Curious how reps avoid losing updates when coverage dips on site?"
            )
        dm = (
            f"Thanks for connecting, {first}. {symptom}\n\n"
            f"We recently solved that exact problem in {proof_name} using an offline-first Flutter app with conflict-safe sync on reconnect, plus automated ops alerts.\n\n"
            f"Put together a 1-page workflow blueprint outlining that architecture for {company_name}. Happy to share if useful."
        )
    elif pillar == "ai_agents":
        note = (
            f"Hi {first} — saw {company_name}'s docs/FAQ funnel straight into email tickets without an AI triage layer. "
            f"How are you keeping repetitive queries off your core engineering team?"
        )
        dm = (
            f"Thanks for connecting, {first}. {symptom}\n\n"
            f"We built {proof_name} to ground AI responses in verified company docs and email threads via MCP, with permission checks and human handoff when edge cases appear.\n\n"
            f"Drafted a 3-step architecture diagram showing how that connects safely to {company_name}'s current stack. Happy to drop the link if relevant."
        )
    else:
        note = (
            f"Hi {first} — noticed {company_name} pairs manual WhatsApp links with PDF/Excel intake. "
            f"Curious how your ops team avoids re-typing those documents into internal trackers each day?"
        )
        dm = (
            f"Thanks for connecting, {first}. {symptom}\n\n"
            f"We eliminated that manual re-entry loop in {proof_name} by combining OCR/document parsing with automated WhatsApp Cloud API nudges and verified webhook updates.\n\n"
            f"Sketched a 1-page blueprint showing how that workflow plugs into {company_name}. Happy to share the link if useful."
        )

    followup = (
        f"Sharing the 1-page engineering blueprint for {company_name} here in case your team is reviewing workflow bottlenecks this quarter — "
        f"no deck, just the 3-node architecture and how we built {proof_name}."
    )

    # Guarantee hard char ceiling before returning.
    if len(note) > 280:
        note = rewrite_engineering_tone(note, max_chars=278)

    return {"connection_note": note, "solution_dm": dm, "followup_dm": followup}


def diagnose_company(
    *,
    company_name: str,
    company_domain: str,
    website_url: str,
    contact_name: str,
    contact_role: str,
    geography: str,
    industry: str,
    signals: dict[str, Any],
    notes: str = "",
    db: Any | None = None,
) -> dict[str, Any]:
    """Run complete 4-pillar problem diagnosis, proof matching, copy generation & linting."""
    domain = normalize_domain(company_domain or website_url)
    url = normalize_url(website_url or domain)
    pillar, proof_key, pain_score = classify_pillar_and_proof(
        industry=industry, signals=signals, notes=notes
    )
    case_study = CASE_STUDIES[proof_key]
    pillar_meta = PILLARS[pillar]

    symptom, bottleneck, architecture_steps = _build_symptom_and_architecture(
        company_name=company_name,
        industry=industry,
        signals=signals,
        pillar=pillar,
        case_study=case_study,
    )

    det_copy = _deterministic_copy(
        company_name=company_name,
        contact_name=contact_name,
        pillar=pillar,
        signals=signals,
        case_study=case_study,
        symptom=symptom,
    )

    prompt = (
        f"Company: {company_name} ({domain})\n"
        f"Contact: {contact_name} ({contact_role})\n"
        f"Industry: {industry} | Market: {geography}\n"
        f"Primary Pillar: {pillar_meta['label']}\n"
        f"Observed Symptom: {symptom}\n"
        f"Bottleneck: {bottleneck}\n"
        f"SyncGaze Case Study: {case_study['name']} — {case_study['headline']}\n"
    )
    copy_bundle, copy_engine = generate_with_fallback(prompt, det_copy, db=db)

    lint_report = lint_sequence(
        copy_bundle["connection_note"],
        copy_bundle["solution_dm"],
        copy_bundle["followup_dm"],
    )
    # If an external LLM slipped a banned term or exceeded char count, fall back to clean deterministic copy.
    if not lint_report["passed"] and copy_engine != "deterministic_engine":
        copy_bundle = det_copy
        copy_engine = "deterministic_engine"
        lint_report = lint_sequence(
            copy_bundle["connection_note"],
            copy_bundle["solution_dm"],
            copy_bundle["followup_dm"],
        )

    slug_hint = f"{_slugify_part(company_name)}-{_slugify_part(domain.split('.')[0])}"[:40]

    return {
        "company_name": company_name.strip(),
        "company_domain": domain,
        "website_url": url,
        "contact_name": contact_name.strip() or "Operations Lead",
        "contact_role": contact_role.strip() or "Founder / Operations",
        "geography": geography if geography in ("India", "Global") else "India",
        "industry": industry.strip() or "SME Operations",
        "signals": signals,
        "pillar": pillar,
        "pillar_label": pillar_meta["label"],
        "pain_score": pain_score,
        "detected_symptom": symptom,
        "operational_bottleneck": bottleneck,
        "proposed_architecture": architecture_steps,
        "matched_case_study": proof_key,
        "matched_case_study_name": case_study["name"],
        "connection_note": copy_bundle["connection_note"],
        "solution_dm": copy_bundle["solution_dm"],
        "followup_dm": copy_bundle["followup_dm"],
        "copy_engine": copy_engine,
        "lint_report": lint_report,
        "blueprint_slug": slug_hint,
    }
