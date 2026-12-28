"""Main SyncGaze GazeLead Workspace views, HTMX-ready modular partials & favicon."""
from __future__ import annotations

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render

from gazelead.auth_bridge import get_current_actor, list_team_members
from gazelead.catalog import CASE_STUDIES, PILLARS
from gazelead.db import get_backend_label, get_db

PARTIAL_TEMPLATES = {
    "queue": "gazelead/queue.html",
    "scanner": "gazelead/scanner.html",
    "composer": "gazelead/composer.html",
    "playbooks": "gazelead/playbooks.html",
    "integrations": "gazelead/integrations.html",
    "audit_logs": "gazelead/audit_logs.html",
}

FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="7" fill="#0f172a"/>'
    '<text x="16" y="21" text-anchor="middle" fill="#ffffff" '
    'font-family="Arial,sans-serif" font-size="14" font-weight="800">SG</text>'
    "</svg>"
)


def _base_context(request: HttpRequest) -> dict:
    db = get_db()
    actor = get_current_actor(request, db=db)
    team = list_team_members(db)
    return {
        "actor": actor,
        "team": team,
        "pillars": list(PILLARS.values()),
        "case_studies": list(CASE_STUDIES.values()),
        "backend_label": get_backend_label(db),
    }


def workspace_view(request: HttpRequest) -> HttpResponse:
    return render(request, "gazelead/workspace.html", _base_context(request))


def partial_section_view(request: HttpRequest, section: str) -> HttpResponse:
    tpl = PARTIAL_TEMPLATES.get(section)
    if not tpl:
        raise Http404(f"Unknown section partial: {section}")
    return render(request, tpl, _base_context(request))


def favicon_view(request: HttpRequest) -> HttpResponse:
    return HttpResponse(FAVICON_SVG, content_type="image/svg+xml")
