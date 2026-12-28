"""Role-based auth bridge & audit ledger compatible with SyncGaze Workspace SSO.

Supports:
1. Signed SyncGaze Workspace SSO header (`X-SyncGaze-SSO`) when mounted inside
   SyncGaze Workspace (`SYNCGAZE_SSO_SECRET` configured).
2. Signed-cookie team actor session for standalone local/staging operations.
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone
from functools import wraps
from typing import Any, Callable

from django.conf import settings
from django.http import HttpRequest, JsonResponse

from gazelead.db import get_db

SYNCGAZE_TEAM_SEED: list[dict[str, Any]] = [
    {
        "user_id": "gowtham_teki",
        "name": "Gowtham Teki",
        "title": "Chief Research Officer (CRO)",
        "role": "admin",
        "email": "gowtham@syncgaze.in",
        "linkedin_url": "https://www.linkedin.com/in/gowtham-teki-syncgaze/",
        "daily_connection_cap": 25,
        "daily_dm_cap": 40,
        "avatar_initials": "GT",
    },
    {
        "user_id": "appikonda_sai",
        "name": "Appikonda Sai",
        "title": "Managing Director & Founder",
        "role": "admin",
        "email": "sai@syncgaze.in",
        "linkedin_url": "https://www.linkedin.com/in/appikonda-sai-syncgaze/",
        "daily_connection_cap": 25,
        "daily_dm_cap": 40,
        "avatar_initials": "AS",
    },
    {
        "user_id": "satya_vardhan",
        "name": "Ande Satya Vardhan",
        "title": "Executive Director & CMO",
        "role": "admin",
        "email": "satya@syncgaze.in",
        "linkedin_url": "https://www.linkedin.com/in/satya-vardhan-syncgaze/",
        "daily_connection_cap": 25,
        "daily_dm_cap": 40,
        "avatar_initials": "SV",
    },
    {
        "user_id": "surya_siddhardha",
        "name": "Kancherla Jaya Surya Siddhardha",
        "title": "Executive Director & COO",
        "role": "admin",
        "email": "surya@syncgaze.in",
        "linkedin_url": "https://www.linkedin.com/in/surya-siddhardha-syncgaze/",
        "daily_connection_cap": 25,
        "daily_dm_cap": 40,
        "avatar_initials": "JS",
    },
    {
        "user_id": "aarav_intern",
        "name": "Aarav Rao",
        "title": "Sales Intern (India Verticals)",
        "role": "rep",
        "email": "aarav.sales@syncgaze.in",
        "linkedin_url": "https://www.linkedin.com/in/aarav-rao-syncgaze/",
        "daily_connection_cap": 25,
        "daily_dm_cap": 40,
        "avatar_initials": "AR",
    },
    {
        "user_id": "priya_intern",
        "name": "Priya Nair",
        "title": "Growth Intern (Global SaaS)",
        "role": "rep",
        "email": "priya.growth@syncgaze.in",
        "linkedin_url": "https://www.linkedin.com/in/priya-nair-syncgaze/",
        "daily_connection_cap": 25,
        "daily_dm_cap": 40,
        "avatar_initials": "PN",
    },
]

SESSION_ACTOR_KEY = "gazelead_actor_id"
DEFAULT_ACTOR_ID = "gowtham_teki"


def _clean_user_doc(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    if not doc:
        return None
    out = dict(doc)
    out.pop("_id", None)
    return out


def list_team_members(db: Any | None = None) -> list[dict[str, Any]]:
    database = db or get_db()
    rows = list(database["gazelead_team"].find({}).sort("role", 1))
    return [_clean_user_doc(r) for r in rows if r]


def _resolve_sso_actor(request: HttpRequest, db: Any) -> dict[str, Any] | None:
    """Validate optional SyncGaze Workspace SSO header (`uid:sig`)."""
    secret = getattr(settings, "SYNCGAZE_SSO_SECRET", "")
    header = request.headers.get("X-SyncGaze-SSO", "").strip()
    if not secret or not header or ":" not in header:
        return None
    uid, sig = header.split(":", 1)
    expected = hmac.new(
        secret.encode("utf-8"), uid.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return None
    return _clean_user_doc(db["gazelead_team"].find_one({"user_id": uid}))


def get_current_actor(request: HttpRequest, db: Any | None = None) -> dict[str, Any]:
    """Resolve current acting SyncGaze team member (defaults to CRO admin locally)."""
    database = db or get_db()

    sso_actor = _resolve_sso_actor(request, database)
    if sso_actor:
        return sso_actor

    actor_id = request.session.get(SESSION_ACTOR_KEY) or request.headers.get(
        "X-GazeLead-Actor", ""
    ).strip()
    if actor_id:
        doc = database["gazelead_team"].find_one({"user_id": actor_id})
        if doc:
            return _clean_user_doc(doc)  # type: ignore[return-value]

    fallback = database["gazelead_team"].find_one({"user_id": DEFAULT_ACTOR_ID})
    if fallback:
        return _clean_user_doc(fallback)  # type: ignore[return-value]

    # Safety fallback if team collection was not seeded yet.
    return dict(SYNCGAZE_TEAM_SEED[0])


def set_current_actor(request: HttpRequest, user_id: str, db: Any | None = None) -> dict[str, Any] | None:
    database = db or get_db()
    doc = database["gazelead_team"].find_one({"user_id": user_id})
    if not doc:
        return None
    request.session[SESSION_ACTOR_KEY] = user_id
    return _clean_user_doc(doc)


def require_role(*allowed_roles: str) -> Callable:
    """Restrict a Django view to specific GazeLead RBAC roles (`admin`, `rep`)."""

    def decorator(view_func: Callable) -> Callable:
        @wraps(view_func)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
            actor = get_current_actor(request)
            if actor.get("role") not in allowed_roles:
                return JsonResponse(
                    {
                        "ok": False,
                        "error": f"Role '{actor.get('role')}' is not authorized for this action. Requires: {', '.join(allowed_roles)}.",
                    },
                    status=403,
                )
            request.gazelead_actor = actor  # type: ignore[attr-defined]
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator


def record_audit_log(
    db: Any,
    *,
    actor_id: str,
    actor_name: str,
    actor_role: str,
    action: str,
    lead_id: str = "",
    summary: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append an immutable entry to gazelead_audit_logs."""
    now = datetime.now(timezone.utc)
    entry = {
        "timestamp": now,
        "actor_id": actor_id,
        "actor_name": actor_name,
        "actor_role": actor_role,
        "action": action,
        "lead_id": str(lead_id or ""),
        "summary": summary[:400],
        "metadata": metadata or {},
    }
    db["gazelead_audit_logs"].insert_one(entry)
    return entry
