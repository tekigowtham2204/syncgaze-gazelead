"""Public, login-free 1-page SyncGaze Solution Architecture Blueprint view."""
from __future__ import annotations

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render

from gazelead.db import get_db
from gazelead.services.blueprint_gen import record_blueprint_view


def public_blueprint_view(request: HttpRequest, slug: str) -> HttpResponse:
    db = get_db()
    bp = record_blueprint_view(
        db,
        slug,
        user_agent=request.META.get("HTTP_USER_AGENT", ""),
    )
    if not bp:
        raise Http404("Solution Blueprint not found or not yet published.")

    steps = bp.get("architecture_diagram_steps") or []
    # Pad gracefully to 3 visual diagram nodes if needed
    while len(steps) < 3:
        steps.append({"step": f"{len(steps)+1}. Stage", "title": "Configured Step", "detail": "Scoped during discovery."})

    return render(
        request,
        "gazelead/public_blueprint.html",
        {
            "bp": bp,
            "node_1": steps[0],
            "node_2": steps[1],
            "node_3": steps[2],
            "case_study": bp.get("case_study_proof") or {},
        },
    )
