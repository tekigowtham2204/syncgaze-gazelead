"""SyncGaze canonical product/service catalog, portfolio proof points, and seed data.

Grounded strictly in SyncGaze Private Limited's production systems (syncgaze.in).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from gazelead.auth_bridge import SYNCGAZE_TEAM_SEED, record_audit_log

PILLARS: dict[str, dict[str, str]] = {
    "web_apps": {
        "key": "web_apps",
        "label": "Web Apps & Dashboards",
        "short": "Web & Dashboards",
        "tagline": "Custom Django + React operational portals, soft-lock booking & RBAC",
        "badge_class": "badge-web",
    },
    "mobile_desktop_apps": {
        "key": "mobile_desktop_apps",
        "label": "Mobile & Desktop Apps",
        "short": "Apps (Flutter / Qt6)",
        "tagline": "Offline-first Flutter (Android/iOS) & Qt6 C++ desktop apps",
        "badge_class": "badge-app",
    },
    "ai_agents": {
        "key": "ai_agents",
        "label": "AI Agents & MCP",
        "short": "AI Agents",
        "tagline": "Domain-grounded AI assistants, multi-LLM fallback & MCP workflows",
        "badge_class": "badge-ai",
    },
    "automations": {
        "key": "automations",
        "label": "Workflow Automations",
        "short": "Automations",
        "tagline": "WhatsApp Cloud API triggers, OCR/PDF parsing & APScheduler jobs",
        "badge_class": "badge-auto",
    },
}

CASE_STUDIES: dict[str, dict[str, Any]] = {
    "pj_car_rentals": {
        "key": "pj_car_rentals",
        "name": "PJ Car Rentals",
        "domain": "pjcarrentals.com",
        "pillar": "web_apps",
        "headline": "15-minute soft-lock booking engine with KYC verification and triple auth",
        "summary": (
            "Replaced manual callback scheduling with a 1,330-line booking API, "
            "15-minute availability soft-locks, automated 90-day ID document expiry, "
            "Razorpay advance checkout, and 2FA + TOTP + Passkey security."
        ),
        "metrics": ["1,330-line Booking API", "15-min Soft Locks", "2FA + TOTP + Passkeys", "90-day Doc Cleanup"],
        "stack": "Django 5.0 · PyMongo · Razorpay · APScheduler · WebAuthn",
        "url": "https://syncgaze.in/portfolio/",
    },
    "bimasaarthi": {
        "key": "bimasaarthi",
        "name": "BimaSaarthi",
        "domain": "syncgaze.in/portfolio",
        "pillar": "mobile_desktop_apps",
        "headline": "Offline-first Flutter field app + WhatsApp Cloud API + bulk PDF/Excel ingestion",
        "summary": (
            "Built for field agents tracking 500–1,000+ active policies with patchy mobile coverage. "
            "Pairs an offline-first Flutter + Drift app with automated WhatsApp Cloud API reminders, "
            "bulk LIC Merchant Portal Excel/PDF parsing, AES-256-GCM encryption, and a 4-provider "
            "AI assistant fallback chain (Gemini → NVIDIA NIM → OpenRouter → Grok)."
        ),
        "metrics": ["500–1,000+ Policies", "126 Automated Tests", "Offline-First Sync", "4-LLM Fallback Chain"],
        "stack": "Django 5.1 · Flutter + Drift · PyMongo · WhatsApp Cloud API · AES-256-GCM",
        "url": "https://syncgaze.in/portfolio/",
    },
    "syncgaze_workspace": {
        "key": "syncgaze_workspace",
        "name": "SyncGaze Workspace",
        "domain": "syncgaze.in",
        "pillar": "web_apps",
        "headline": "Internal operations dashboard replacing spreadsheets across 8+ modules",
        "summary": (
            "The multi-tenant operations platform SyncGaze runs its own team on daily: "
            "SLA-aware task tracking, CRM pipelines, SMTP rotation, WhatsApp templates, "
            "Razorpay reconciliation, scheduled APScheduler jobs, and append-only audit logs."
        ),
        "metrics": ["8+ Live Modules", "2FA + RBAC", "Audit-Safe Ledger", "APScheduler Jobs"],
        "stack": "Django · PyMongo · HTMX + Alpine · APScheduler · Razorpay",
        "url": "https://syncgaze.in/services/",
    },
    "spirit_org": {
        "key": "spirit_org",
        "name": "Spirit Organization (LPU)",
        "domain": "spirit.org.in",
        "pillar": "web_apps",
        "headline": "5-role campus operations platform with GPS + QR attendance & PhonePe",
        "summary": (
            "End-to-end university organization & event operations across 50+ MongoDB collections, "
            "400+ event participants, geolocation-validated QR attendance, recruitment tracking, "
            "automated certificates, and PhonePe registration handling with zero downtime."
        ),
        "metrics": ["400+ Participants", "50+ Collections", "5-Role RBAC", "0 Downtime"],
        "stack": "Django · PyMongo · APScheduler · PhonePe · WebAuthn",
        "url": "https://syncgaze.in/portfolio/",
    },
    "software_showroom": {
        "key": "software_showroom",
        "name": "The Software Showroom",
        "domain": "thesoftwareshowroom",
        "pillar": "web_apps",
        "headline": "ORM-less Django SaaS catalog with 500MB+ video streaming & tag matching",
        "summary": (
            "8,000+ lines of custom Django + pure PyMongo architecture featuring chunked Azure "
            "Blob video uploads (500MB+), OpenCV auto-thumbnails, custom signed-cookie auth, "
            "and a 3-tier partner & software recommendation algorithm."
        ),
        "metrics": ["8,000+ LOC", "500MB+ Video Stream", "3-Tier Match Algo", "Pure PyMongo"],
        "stack": "Django 5.0 · PyMongo · Azure Blob · OpenCV",
        "url": "https://syncgaze.in/portfolio/",
    },
    "spliqo": {
        "key": "spliqo",
        "name": "Spliqo",
        "domain": "syncgaze.in/portfolio",
        "pillar": "automations",
        "headline": "Receipt OCR ingestion, integer-paise math & webhook settlement automation",
        "summary": (
            "Shared-expense PWA powered by Tesseract receipt OCR to eliminate manual typing, "
            "daily recurring expense jobs, WebSocket live updates, and signature-verified "
            "Razorpay settlement webhooks with zero rounding drift."
        ),
        "metrics": ["Tesseract OCR", "₹0 Rounding Drift", "Live WebSockets", "Verified Webhooks"],
        "stack": "Laravel 12 · MongoDB · Tesseract OCR · Razorpay · Reverb",
        "url": "https://syncgaze.in/portfolio/",
    },
    "syncgaze_mcp": {
        "key": "syncgaze_mcp",
        "name": "SyncGaze MCP & AI Agents",
        "domain": "mail.syncgaze.in",
        "pillar": "ai_agents",
        "headline": "Natural-language AI workflow agent connected to business email & tasks",
        "summary": (
            "Connects ChatGPT, Claude, and Gemini directly to SyncGaze Mail via Model Context "
            "Protocol so teams can search threads, summarize client conversations, extract "
            "action items, and run permission-checked workflows without tab switching."
        ),
        "metrics": ["MCP Standardized", "Permission-Checked", "Inbox & Task Triage", "Multi-LLM Ready"],
        "stack": "Python · MCP · WebSockets · Multi-LLM Fallback",
        "url": "https://syncgaze.in/services/",
    },
    "syncgaze_connect": {
        "key": "syncgaze_connect",
        "name": "SyncGaze Connect & Mail App",
        "domain": "connect.syncgaze.in",
        "pillar": "mobile_desktop_apps",
        "headline": "Cross-platform Qt6 C++ desktop & Google Play Android engineering",
        "summary": (
            "60FPS WebRTC remote desktop & file-sync platform built in Qt6 C++ and Django "
            "alongside the live SyncGaze Mail Android app on Google Play—plus ready-made "
            "Attendance/HR, EV Charging driver app, and DPDP Exam Proctoring systems."
        ),
        "metrics": ["60FPS WebRTC", "Qt6 Cross-Platform", "Live on Google Play", "100MB E2E Sync"],
        "stack": "Qt6 C++ · Flutter · Django Channels · WebRTC",
        "url": "https://syncgaze.in/products/",
    },
    "kollati_group": {
        "key": "kollati_group",
        "name": "Kollati Group",
        "domain": "kollatigroup.com",
        "pillar": "web_apps",
        "headline": "Bilingual interactive policy platform with custom staff CMS & lead pipeline",
        "summary": (
            "Replaced static PDF reports with an instant English/Telugu web platform backed by "
            "a custom staff dashboard, rate-limited lead capture, auto-reply workflows, and a "
            "revision-tracked internal notebook."
        ),
        "metrics": ["EN + TE Bilingual", "Custom Staff CMS", "Page Revision History", "Offline PWA"],
        "stack": "Django 4.2 · MongoDB · PostgreSQL · Three.js · GSAP",
        "url": "https://syncgaze.in/portfolio/",
    },
}

DEFAULT_PLAYBOOKS: list[dict[str, Any]] = [
    {
        "slug": "rentals-fleet-softlock",
        "title": "Vehicle / Fleet & Equipment Rentals",
        "geography": "Both",
        "industry": "Rentals & Fleet",
        "pillar": "web_apps",
        "target_titles": ["Founder", "COO", "Operations Head"],
        "xray_query_template": 'site:linkedin.com/in ("Founder" OR "COO" OR "Operations") ("car rental" OR "fleet" OR "equipment rental") ("India" OR "Dubai" OR "UAE")',
        "pain_hypothesis": "Static enquiry/callback forms force ops teams to verify availability manually, causing double-bookings and manual KYC follow-up.",
        "solution_template": "Self-serve booking engine with 15-min soft locks, Razorpay/Stripe advance holds, and automated KYC doc expiry workflows.",
        "default_case_study": "pj_car_rentals",
    },
    {
        "slug": "insurance-field-ops-offline",
        "title": "Insurance, FinTech & Field Sales Ops",
        "geography": "India",
        "industry": "Insurance & Field Ops",
        "pillar": "mobile_desktop_apps",
        "target_titles": ["Director", "VP Operations", "Managing Partner"],
        "xray_query_template": 'site:linkedin.com/in ("Director" OR "Head of Operations" OR "Founder") ("insurance broker" OR "field sales" OR "NBFC" OR "agency") "India"',
        "pain_hypothesis": "Field reps lose client notes in patchy network zones and track policy/loan renewals inside static Excel registers.",
        "solution_template": "Offline-first Flutter app with local DB sync on reconnect, paired with automated WhatsApp Cloud API renewal digests and bulk Excel/PDF import.",
        "default_case_study": "bimasaarthi",
    },
    {
        "slug": "campus-edtech-proctoring",
        "title": "Colleges, Coaching & Test Prep",
        "geography": "Both",
        "industry": "Education & EdTech",
        "pillar": "web_apps",
        "target_titles": ["Registrar", "COO", "Head of Technology", "Founder"],
        "xray_query_template": 'site:linkedin.com/in ("Founder" OR "Dean" OR "COO" OR "Head of IT") ("coaching" OR "university" OR "edtech" OR "exam") ("India" OR "UK")',
        "pain_hypothesis": "Event/exam registrations, attendance sheets, and certificate issuance run across disconnected forms and spreadsheets.",
        "solution_template": "Multi-role campus portal with GPS+QR attendance, DPDP-aligned exam proctoring, automated certificates, and live payment tracking.",
        "default_case_study": "spirit_org",
    },
    {
        "slug": "logistics-clinic-sme-ops",
        "title": "Logistics, Clinics & Multi-Branch SMEs",
        "geography": "Both",
        "industry": "Logistics & SME Operations",
        "pillar": "web_apps",
        "target_titles": ["COO", "Head of Operations", "Managing Director"],
        "xray_query_template": 'site:linkedin.com/in ("COO" OR "Head of Operations" OR "Founder") ("logistics" OR "multi-branch" OR "diagnostics" OR "supply chain") ("Bengaluru" OR "Hyderabad" OR "London")',
        "pain_hypothesis": "Hiring MIS/Excel executives signals branch coordination, SLA tracking, and approvals still live in spreadsheets and chat threads.",
        "solution_template": "Custom internal operations dashboard with role-based approvals, SLA overdue alerts, CRM/client history, and full audit trails.",
        "default_case_study": "syncgaze_workspace",
    },
    {
        "slug": "b2b-saas-ai-triage",
        "title": "B2B SaaS & Support-Heavy Platforms",
        "geography": "Global",
        "industry": "SaaS & Technology",
        "pillar": "ai_agents",
        "target_titles": ["CTO", "Head of Product", "VP Support", "Founder"],
        "xray_query_template": 'site:linkedin.com/in ("CTO" OR "VP Support" OR "Founder") ("B2B SaaS" OR "platform") ("US" OR "UK" OR "Singapore" OR "EU")',
        "pain_hypothesis": "Static FAQ docs and ticket forms push repetitive product queries onto human reps while inbox follow-ups slip through manual triage.",
        "solution_template": "Domain-grounded AI agent with human handover, permission-checked internal actions, MCP email integration, and multi-LLM fallback.",
        "default_case_study": "syncgaze_mcp",
    },
    {
        "slug": "d2c-wholesale-whatsapp-ocr",
        "title": "D2C & Wholesale Distributors",
        "geography": "Both",
        "industry": "E-Commerce & Distribution",
        "pillar": "automations",
        "target_titles": ["Founder", "Operations Director", "Supply Chain Head"],
        "xray_query_template": 'site:linkedin.com/in ("Founder" OR "Operations Director") ("wholesale" OR "distributor" OR "D2C") ("India" OR "UAE" OR "UK")',
        "pain_hypothesis": "Raw wa.me links and emailed PDF purchase orders force teams to re-type orders, reconcile invoices, and send follow-ups manually.",
        "solution_template": "Automated OCR/PDF order ingestion + WhatsApp Cloud API templates + signature-verified payment webhook reconciliation.",
        "default_case_study": "spliqo",
    },
    {
        "slug": "ev-charging-hardware-control",
        "title": "EV Charging & Hardware Networks",
        "geography": "Both",
        "industry": "EV & Hardware Ops",
        "pillar": "mobile_desktop_apps",
        "target_titles": ["CTO", "VP Engineering", "Head of Operations"],
        "xray_query_template": 'site:linkedin.com/in ("CTO" OR "Head of Product" OR "Founder") ("EV charging" OR "IoT" OR "fleet telemetry") ("India" OR "EU" OR "US")',
        "pain_hypothesis": "Hardware stations and field engineers lack unified live monitoring, offline-capable driver apps, or cross-platform desktop diagnostics.",
        "solution_template": "Live station operations dashboard paired with a Flutter driver app (payments + alerts) or Qt6 C++ cross-platform hardware control tool.",
        "default_case_study": "syncgaze_connect",
    },
    {
        "slug": "policy-associations-bilingual-cms",
        "title": "Public Policy, Associations & Media",
        "geography": "India",
        "industry": "Public Policy & Institutions",
        "pillar": "web_apps",
        "target_titles": ["Executive Director", "Communications Head", "Founder"],
        "xray_query_template": 'site:linkedin.com/in ("Director" OR "Founder" OR "Program Head") ("policy" OR "foundation" OR "association") "India"',
        "pain_hypothesis": "Static PDF publications and generic contact forms prevent regional language reach and lose inbound stakeholder enquiries.",
        "solution_template": "Interactive bilingual portal (e.g., English + regional language) backed by a custom staff CMS, lead pipeline, and revision-tracked wiki.",
        "default_case_study": "kollati_group",
    },
]


def _seed_sample_leads(db: Any) -> None:
    """Seed 6 realistic, lint-verified leads across all 4 SyncGaze pillars & workflow stages."""
    from gazelead.services.blueprint_gen import upsert_blueprint_for_lead
    from gazelead.services.diagnostics import diagnose_company

    now = datetime.now(timezone.utc)
    six_days_ago = now - timedelta(days=6)
    two_days_ago = now - timedelta(days=2)

    samples = [
        {
            "company_name": "Deccan Drive Fleet",
            "company_domain": "deccandrivefleet.in",
            "website_url": "https://deccandrivefleet.in",
            "contact_name": "Karthik Reddy",
            "contact_role": "Founder & Operations Head",
            "contact_email": "ops@deccandrivefleet.in",
            "linkedin_url": "https://www.linkedin.com/in/karthik-reddy-deccan/",
            "geography": "India",
            "industry": "Rentals & Fleet",
            "signals": {
                "has_portal": False,
                "has_booking_lock": False,
                "has_static_form": True,
                "raw_whatsapp_link": True,
                "has_ai_chat": False,
                "play_store_app": None,
                "has_pdf_excel_workflows": True,
                "hiring_manual_roles": ["Booking Coordinator"],
                "tech_markers": ["WordPress", "Static Contact Form"],
            },
            "status": "approved",
            "discovered_by_id": "aarav_intern",
            "approved_by_id": "gowtham_teki",
            "assigned_to_id": "appikonda_sai",
            "created_at": two_days_ago,
            "connection_sent_at": None,
        },
        {
            "company_name": "Coastal FinServe Advisors",
            "company_domain": "coastalfinserve.in",
            "website_url": "https://coastalfinserve.in",
            "contact_name": "Meenakshi Iyer",
            "contact_role": "Managing Director",
            "contact_email": "meenakshi@coastalfinserve.in",
            "linkedin_url": "https://www.linkedin.com/in/meenakshi-iyer-finserve/",
            "geography": "India",
            "industry": "Insurance & Field Ops",
            "signals": {
                "has_portal": False,
                "has_booking_lock": False,
                "has_static_form": True,
                "raw_whatsapp_link": True,
                "has_ai_chat": False,
                "play_store_app": {"rating": 2.9, "issues": ["offline sync", "login reset"]},
                "has_pdf_excel_workflows": True,
                "hiring_manual_roles": ["MIS Excel Executive"],
                "tech_markers": ["Legacy Portal", "PDF Downloads"],
            },
            "status": "pending_approval",
            "discovered_by_id": "aarav_intern",
            "approved_by_id": "",
            "assigned_to_id": "aarav_intern",
            "created_at": now - timedelta(hours=14),
            "connection_sent_at": None,
        },
        {
            "company_name": "Northbridge Cloud Ops",
            "company_domain": "northbridgecloud.co.uk",
            "website_url": "https://northbridgecloud.co.uk",
            "contact_name": "Oliver Grant",
            "contact_role": "VP Product & Support",
            "contact_email": "oliver@northbridgecloud.co.uk",
            "linkedin_url": "https://www.linkedin.com/in/oliver-grant-nbcloud/",
            "geography": "Global",
            "industry": "SaaS & Technology",
            "signals": {
                "has_portal": True,
                "has_booking_lock": False,
                "has_static_form": True,
                "raw_whatsapp_link": False,
                "has_ai_chat": False,
                "has_faq_heavy": True,
                "play_store_app": None,
                "has_pdf_excel_workflows": False,
                "hiring_manual_roles": ["L1 Chat Support Specialist"],
                "tech_markers": ["Static FAQ Docs", "mailto Support"],
            },
            "status": "blueprint_viewed",
            "discovered_by_id": "priya_intern",
            "approved_by_id": "gowtham_teki",
            "assigned_to_id": "gowtham_teki",
            "created_at": now - timedelta(days=4),
            "connection_sent_at": now - timedelta(days=3),
            "blueprint_views": 3,
        },
        {
            "company_name": "GulfSupply Wholesale",
            "company_domain": "gulfsupplytrade.ae",
            "website_url": "https://gulfsupplytrade.ae",
            "contact_name": "Tariq Al Mansoor",
            "contact_role": "Operations Director",
            "contact_email": "tariq@gulfsupplytrade.ae",
            "linkedin_url": "https://www.linkedin.com/in/tariq-mansoor-gulf/",
            "geography": "Global",
            "industry": "E-Commerce & Distribution",
            "signals": {
                "has_portal": False,
                "has_booking_lock": False,
                "has_static_form": True,
                "raw_whatsapp_link": True,
                "has_ai_chat": False,
                "play_store_app": None,
                "has_pdf_excel_workflows": True,
                "hiring_manual_roles": ["Manual Data Entry Operator"],
                "tech_markers": ["wa.me Order Link", "PDF Purchase Orders"],
            },
            "status": "connection_sent",
            "discovered_by_id": "priya_intern",
            "approved_by_id": "satya_vardhan",
            "assigned_to_id": "priya_intern",
            "created_at": six_days_ago - timedelta(days=1),
            "connection_sent_at": six_days_ago,
        },
        {
            "company_name": "VidyaSpark Campus Network",
            "company_domain": "vidyaspark.edu.in",
            "website_url": "https://vidyaspark.edu.in",
            "contact_name": "Ananya Deshmukh",
            "contact_role": "COO",
            "contact_email": "ananya@vidyaspark.edu.in",
            "linkedin_url": "https://www.linkedin.com/in/ananya-deshmukh-vidya/",
            "geography": "India",
            "industry": "Education & EdTech",
            "signals": {
                "has_portal": False,
                "has_booking_lock": False,
                "has_static_form": True,
                "raw_whatsapp_link": True,
                "has_ai_chat": False,
                "play_store_app": None,
                "has_pdf_excel_workflows": True,
                "hiring_manual_roles": ["Exam Operations Coordinator"],
                "tech_markers": ["Google Forms", "Spreadsheet Rosters"],
            },
            "status": "diagnosed",
            "discovered_by_id": "aarav_intern",
            "approved_by_id": "",
            "assigned_to_id": "aarav_intern",
            "created_at": now - timedelta(hours=6),
            "connection_sent_at": None,
        },
        {
            "company_name": "VoltGrid EV Systems",
            "company_domain": "voltgridev.io",
            "website_url": "https://voltgridev.io",
            "contact_name": "Daniel Brooks",
            "contact_role": "CTO",
            "contact_email": "daniel@voltgridev.io",
            "linkedin_url": "https://www.linkedin.com/in/daniel-brooks-voltgrid/",
            "geography": "Global",
            "industry": "EV & Hardware Ops",
            "signals": {
                "has_portal": True,
                "has_booking_lock": False,
                "has_static_form": False,
                "raw_whatsapp_link": False,
                "has_ai_chat": False,
                "play_store_app": {"rating": 3.1, "issues": ["charger map crash", "slow login"]},
                "has_pdf_excel_workflows": False,
                "hiring_manual_roles": [],
                "tech_markers": ["Web-Only Telemetry", "Legacy Driver App"],
            },
            "status": "approved",
            "discovered_by_id": "priya_intern",
            "approved_by_id": "gowtham_teki",
            "assigned_to_id": "surya_siddhardha",
            "created_at": now - timedelta(days=1),
            "connection_sent_at": None,
        },
    ]

    for item in samples:
        diag = diagnose_company(
            company_name=item["company_name"],
            company_domain=item["company_domain"],
            website_url=item["website_url"],
            contact_name=item["contact_name"],
            contact_role=item["contact_role"],
            geography=item["geography"],
            industry=item["industry"],
            signals=item["signals"],
            db=db,
        )
        lead_doc = {
            **diag,
            "contact_email": item["contact_email"],
            "linkedin_url": item["linkedin_url"],
            "status": item["status"],
            "discovered_by_id": item["discovered_by_id"],
            "approved_by_id": item["approved_by_id"],
            "assigned_to_id": item["assigned_to_id"],
            "timestamps": {
                "created_at": item["created_at"],
                "approved_at": item["created_at"] if item["approved_by_id"] else None,
                "connection_sent_at": item["connection_sent_at"],
                "accepted_at": None,
                "last_touch_at": item["connection_sent_at"] or item["created_at"],
            },
            "created_at": item["created_at"],
            "updated_at": item["created_at"],
        }
        res = db["gazelead_leads"].insert_one(lead_doc)
        lead_doc["_id"] = res.inserted_id
        bp = upsert_blueprint_for_lead(
            db,
            lead_doc,
            publish=item["status"] in ("approved", "connection_sent", "blueprint_viewed"),
        )
        if item.get("blueprint_views"):
            db["gazelead_blueprints"].update_one(
                {"slug": bp["slug"]},
                {
                    "$set": {
                        "view_count": item["blueprint_views"],
                        "first_viewed_at": now - timedelta(days=1),
                        "last_viewed_at": now - timedelta(hours=3),
                    }
                },
            )

    record_audit_log(
        db,
        actor_id="gowtham_teki",
        actor_name="Gowtham Teki",
        actor_role="admin",
        action="workspace_initialized",
        summary="Initialized SyncGaze GazeLead with 8 India & Global playbooks and 6 diagnosed accounts.",
        metadata={"playbooks": len(DEFAULT_PLAYBOOKS), "sample_leads": len(samples)},
    )
    record_audit_log(
        db,
        actor_id="system",
        actor_name="Blueprint Tracker",
        actor_role="system",
        action="blueprint_viewed",
        summary="Northbridge Cloud Ops opened their 1-page AI Agents Solution Blueprint (3 views).",
        metadata={"company_domain": "northbridgecloud.co.uk", "view_count": 3},
    )


def ensure_seed_data(db: Any) -> None:
    """Idempotently seed team profiles, vertical playbooks, and initial sample leads."""
    for member in SYNCGAZE_TEAM_SEED:
        db["gazelead_team"].update_one(
            {"user_id": member["user_id"]},
            {"$setOnInsert": member},
            upsert=True,
        )

    for pb in DEFAULT_PLAYBOOKS:
        db["gazelead_playbooks"].update_one(
            {"slug": pb["slug"]},
            {"$setOnInsert": pb},
            upsert=True,
        )

    if db["gazelead_leads"].count_documents({}) == 0:
        _seed_sample_leads(db)
