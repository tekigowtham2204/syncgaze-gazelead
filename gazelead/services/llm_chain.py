"""Multi-provider AI fallback chain matching SyncGaze's BimaSaarthi pattern.

Order: Gemini -> NVIDIA NIM -> OpenRouter -> Grok -> Deterministic Composer.
Keys are loaded encrypted from `gazelead_integrations` and decrypted on demand.
"""
from __future__ import annotations

import json
from typing import Any

import requests

from gazelead.services.crypto_vault import decrypt_secret

SYSTEM_PROMPT = (
    "You are a senior solutions architect at SyncGaze Private Limited (syncgaze.in). "
    "Write concise, calm, peer-to-peer LinkedIn outreach focused ONLY on an observed "
    "operational problem and the concrete software architecture that fixes it. "
    "NEVER mention revenue, sales growth, ROI, pricing, discounts, or 'quick 15-min call'. "
    "Keep connection_note under 265 characters and solution_dm under 115 words. "
    "Return valid JSON with keys: connection_note, solution_dm, followup_dm."
)


def _get_provider_keys(db: Any | None) -> dict[str, str]:
    if db is None:
        return {}
    keys: dict[str, str] = {}
    for pk in ("llm_gemini", "llm_nvidia_nim", "llm_openrouter", "llm_grok"):
        doc = db["gazelead_integrations"].find_one({"provider_key": pk})
        if doc and doc.get("api_key_enc"):
            try:
                keys[pk] = decrypt_secret(doc["api_key_enc"])
            except Exception:
                continue
    return keys


def _try_gemini(api_key: str, prompt: str) -> dict[str, str] | None:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": f"{SYSTEM_PROMPT}\n\n{prompt}"}]}],
        "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"},
    }
    resp = requests.post(url, json=payload, timeout=12)
    if resp.status_code != 200:
        return None
    text = (
        resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    )
    return json.loads(text)


def _try_openai_compatible(endpoint: str, api_key: str, model: str, prompt: str) -> dict[str, str] | None:
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "temperature": 0.3,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }
    resp = requests.post(endpoint, headers=headers, json=payload, timeout=12)
    if resp.status_code != 200:
        return None
    raw = resp.json()["choices"][0]["message"]["content"].strip()
    if raw.startswith("```"):
        raw = raw.split("```", 2)[1].lstrip("json").strip()
    return json.loads(raw)


def generate_with_fallback(
    prompt: str,
    deterministic_fallback: dict[str, str],
    db: Any | None = None,
) -> tuple[dict[str, str], str]:
    """Attempt configured LLM chain; fall back smoothly to deterministic copy."""
    keys = _get_provider_keys(db)
    attempts = [
        ("gemini", lambda: _try_gemini(keys["llm_gemini"], prompt) if keys.get("llm_gemini") else None),
        (
            "nvidia_nim",
            lambda: _try_openai_compatible(
                "https://integrate.api.nvidia.com/v1/chat/completions",
                keys["llm_nvidia_nim"],
                "meta/llama-3.1-70b-instruct",
                prompt,
            )
            if keys.get("llm_nvidia_nim")
            else None,
        ),
        (
            "openrouter",
            lambda: _try_openai_compatible(
                "https://openrouter.ai/api/v1/chat/completions",
                keys["llm_openrouter"],
                "google/gemini-2.0-flash-001",
                prompt,
            )
            if keys.get("llm_openrouter")
            else None,
        ),
        (
            "grok",
            lambda: _try_openai_compatible(
                "https://api.x.ai/v1/chat/completions",
                keys["llm_grok"],
                "grok-2-latest",
                prompt,
            )
            if keys.get("llm_grok")
            else None,
        ),
    ]

    for provider_name, fn in attempts:
        try:
            result = fn()
            if (
                isinstance(result, dict)
                and result.get("connection_note")
                and result.get("solution_dm")
            ):
                return (
                    {
                        "connection_note": str(result["connection_note"]).strip(),
                        "solution_dm": str(result["solution_dm"]).strip(),
                        "followup_dm": str(
                            result.get("followup_dm", deterministic_fallback["followup_dm"])
                        ).strip(),
                    },
                    provider_name,
                )
        except Exception:
            continue

    return deterministic_fallback, "deterministic_engine"
