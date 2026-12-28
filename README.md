# SyncGaze GazeLead

Self-hosted, diagnostic LinkedIn lead discovery and outbound engineering engine built for **SyncGaze Private Limited (`syncgaze.in`)** on **Django 5 + pure PyMongo + APScheduler + Manifest V3 Chrome Companion**.

> Diagnoses verifiable operational friction first, pairs it with one matching SyncGaze production system second, and blocks revenue/ROI sales clichés before anything reaches a prospect.

- **Architecture PDF Plan:** [`docs/SyncGaze_GazeLead_Implementation_Plan.pdf`](docs/SyncGaze_GazeLead_Implementation_Plan.pdf)

## Key Capabilities

1. **SSRF-Safe Footprint Scanner (`gazelead/services/scanner.py`)**: Crawls public company sites safely (blocking loopback, RFC 1918, link-local, and metadata IPs) for portal gaps, static callback forms, raw `wa.me/` links, missing AI chat assistants, Play Store gaps, and public LinkedIn links.
2. **4-Pillar Diagnostic Brain (`gazelead/services/diagnostics.py` + `catalog.py`)**: Classifies each lead into `web_apps`, `mobile_desktop_apps`, `ai_agents`, or `automations` and matches it to one real SyncGaze build (*PJ Car Rentals, BimaSaarthi, SyncGaze Workspace, Spirit Org at LPU, The Software Showroom, Spliqo, Kollati Group, SyncGaze Connect, SyncGaze MCP*).
3. **Zero-Revenue-Hype Linter (`gazelead/services/linter.py`)**: Hard approval gate blocking 35+ revenue/ROI/agency clichés, enforcing `<= 280` character connection notes and concise diagnostic DMs, with one-click engineering rewrite.
4. **Shareable 1-Page Solution Blueprints (`/blueprint/<slug>/`)**: Login-free prospect architecture page with inline SVG 3-node system diagram, live view counter, automatic `blueprint_viewed` pipeline status update, and immutable audit log entry.
5. **Multi-User Team Approval Gate & Hybrid Safe Dispatch**:
   - **Sales Intern (`rep`)**: Discover, scan, edit drafts (lint-checked), submit for approval, execute assigned queue (`25 connections / 40 DMs per IST day`).
   - **Leadership (`admin`)**: Single/bulk Approve & Assign, manage AES-256-GCM encrypted integrations, trigger 5-day `mail.syncgaze.in` SMTP fallback, inspect audit logs.
   - **Chrome Companion MV3 (`chrome_extension/` & `/api/extension.zip`)**: Scoped exclusively to `https://www.linkedin.com/in/*` for safe 1-click insertion with zero background bot scraping.
   - **2-Way HMAC-SHA256 Webhook Bridge**: Syncs approved leads out to HeyReach / Unipile / Phantombuster / n8n and receives `invite_accepted`, `message_replied`, and `discovery_booked` events back on `/api/webhooks/linkedin-event/`.

## Local Run

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py check
.venv/bin/python manage.py test gazelead -v 2
.venv/bin/gunicorn -c config/gunicorn.conf.py config.wsgi:application
```

When `MONGODB_URI` is unset locally, `gazelead/db.py` runs the exact pure PyMongo interface backed by `mongomock` persisted to `./data/gazelead_store.json`. In production, set `MONGODB_URI` to connect directly to MongoDB.

## Merging Into SyncGaze Workspace

1. Copy the `gazelead/` directory into the SyncGaze Workspace Django monorepo.
2. Add `"gazelead"` to `INSTALLED_APPS` and mount `path("gazelead/", include("gazelead.urls"))`.
3. Reuse Workspace's existing `MONGODB_URI` / `MONGODB_DB_NAME` environment variables.
4. Point `gazelead/auth_bridge.py` at SyncGaze Workspace's SSO middleware or pass the signed `X-SyncGaze-SSO` header.

## Production Deployment (Indian Linux VPS)

```nginx
server {
    server_name gazelead.syncgaze.in;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

Contact: `info@syncgaze.in` | `+91 94943 65319` | `https://syncgaze.in`
