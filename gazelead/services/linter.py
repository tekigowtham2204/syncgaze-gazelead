"""Zero-Revenue-Hype Linter & Engineering Rewriter (hard approval gate).

Blocks revenue/ROI claims and agency sales clichés, enforces LinkedIn character
limits (Connection Note <= 280 chars, Solution DM <= 130 words), and rewrites
fluff into calm peer-to-peer SyncGaze engineering language.
"""
from __future__ import annotations

import re
from typing import Any

MAX_CONNECTION_NOTE_CHARS = 280
MAX_SOLUTION_DM_WORDS = 130

# 35+ banned revenue/ROI & sales-hype patterns.
BANNED_HYPE_PATTERNS: list[tuple[str, str]] = [
    (r"\bboost\s+revenue\b", "boost revenue"),
    (r"\bincrease\s+revenue\b", "increase revenue"),
    (r"\bmore\s+revenue\b", "more revenue"),
    (r"\bdrive\s+revenue\b", "drive revenue"),
    (r"\brevenue\s+growth\b", "revenue growth"),
    (r"\bmaximize\s+revenue\b", "maximize revenue"),
    (r"\bincrease\s+sales\b", "increase sales"),
    (r"\bboost\s+sales\b", "boost sales"),
    (r"\bmore\s+sales\b", "more sales"),
    (r"\bdouble\s+your\s+sales\b", "double your sales"),
    (r"\btriple\s+your\s+sales\b", "triple your sales"),
    (r"\b\d+x\s*(?:your\s*)?(?:revenue|sales|growth|roi|leads)\b", "Nx revenue/growth claim"),
    (r"\broi\b", "ROI"),
    (r"\breturn\s+on\s+investment\b", "return on investment"),
    (r"\bskyrocket\b", "skyrocket"),
    (r"\bunlock\s+growth\b", "unlock growth"),
    (r"\baccelerate\s+growth\b", "accelerate growth"),
    (r"\bmaximize\s+profits?\b", "maximize profit"),
    (r"\bincrease\s+profits?\b", "increase profit"),
    (r"\bgrow\s+your\s+business\b", "grow your business"),
    (r"\bscale\s+your\s+revenue\b", "scale your revenue"),
    (r"\baffordable\s+(?:rates?|pricing|dev|team|developers?)\b", "affordable pricing cliché"),
    (r"\bcheap\s+(?:dev|developers?|rates?|outsourcing|team)\b", "cheap dev cliché"),
    (r"\bcost[- ]effective\s+(?:agency|dev|solution|outsourcing)\b", "cost-effective agency cliché"),
    (r"\bbest\s+price\b", "best price"),
    (r"\bdiscount\b", "discount"),
    (r"\bleading\s+(?:software|it|web|development)\s+(?:company|agency|firm)\b", "leading agency cliché"),
    (r"\bone[- ]stop\s+(?:shop|solution)\b", "one-stop shop cliché"),
    (r"\bquick\s+15[- ]?min(?:ute)?\s+call\b", "quick 15-min call"),
    (r"\bhop\s+on\s+a\s+(?:quick\s+)?call\b", "hop on a call"),
    (r"\bpick\s+your\s+brain\b", "pick your brain"),
    (r"\bsynerg(?:y|ies)\b", "synergy"),
    (r"\bgame[- ]changer\b", "game-changer"),
    (r"\bcutting[- ]edge\b", "cutting-edge"),
    (r"\brevolutionize\b", "revolutionize"),
    (r"\bno[- ]brainer\b", "no-brainer"),
    (r"\blimited[- ]time\s+offer\b", "limited-time offer"),
    (r"\bguaranteed\s+results?\b", "guaranteed results"),
]

_COMPILED_PATTERNS = [
    (re.compile(pattern, re.IGNORECASE), label) for pattern, label in BANNED_HYPE_PATTERNS
]

REWRITE_REPLACEMENTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:boost|increase|drive|maximize)\s+(?:your\s+)?(?:revenue|sales|profits?)\b", re.I), "remove manual workflow bottlenecks"),
    (re.compile(r"\b\d+x\s*(?:your\s*)?(?:revenue|sales|growth|roi|leads)\b", re.I), "eliminate repetitive manual steps"),
    (re.compile(r"\b(?:unlock|accelerate)\s+growth\b", re.I), "stabilize daily operations"),
    (re.compile(r"\broi\b|\breturn\s+on\s+investment\b", re.I), "operational reliability"),
    (re.compile(r"\bgrow\s+your\s+business\b", re.I), "keep operations running cleanly"),
    (re.compile(r"\b(?:skyrocket|revolutionize|game[- ]changer|cutting[- ]edge|synerg(?:y|ies)|no[- ]brainer)\b", re.I), "reliable"),
    (re.compile(r"\b(?:affordable|cheap|cost[- ]effective)\s+(?:rates?|pricing|dev|developers?|agency|team|solution|outsourcing)\b", re.I), "production-grade engineering team"),
    (re.compile(r"\bleading\s+(?:software|it|web|development)\s+(?:company|agency|firm)\b", re.I), "engineering team at SyncGaze"),
    (re.compile(r"\bone[- ]stop\s+(?:shop|solution)\b", re.I), "single connected platform"),
    (re.compile(r"\b(?:quick\s+15[- ]?min(?:ute)?\s+call|hop\s+on\s+a\s+(?:quick\s+)?call|pick\s+your\s+brain)\b", re.I), "share the 3-step architecture diagram"),
    (re.compile(r"\b(?:best\s+price|discount|limited[- ]time\s+offer|guaranteed\s+results?)\b", re.I), "scoped engineering walkthrough"),
]


def _word_count(text: str) -> int:
    return len([w for w in re.split(r"\s+", (text or "").strip()) if w])


def lint_sequence(
    connection_note: str,
    solution_dm: str,
    followup_dm: str = "",
) -> dict[str, Any]:
    """Validate LinkedIn outreach copy against SyncGaze's Zero-Revenue-Hype policy."""
    flagged_phrases: list[str] = []
    issues: list[str] = []

    fields = [
        ("connection_note", connection_note or ""),
        ("solution_dm", solution_dm or ""),
        ("followup_dm", followup_dm or ""),
    ]

    for field_name, content in fields:
        for regex, label in _COMPILED_PATTERNS:
            if regex.search(content):
                if label not in flagged_phrases:
                    flagged_phrases.append(label)
                issues.append(f"[{field_name}] Contains banned sales/hype phrase: '{label}'.")

    note_len = len((connection_note or "").strip())
    dm_words = _word_count(solution_dm)

    if note_len == 0:
        issues.append("[connection_note] Connection note cannot be empty.")
    elif note_len > MAX_CONNECTION_NOTE_CHARS:
        issues.append(
            f"[connection_note] Too long ({note_len}/{MAX_CONNECTION_NOTE_CHARS} chars)."
        )

    if dm_words == 0:
        issues.append("[solution_dm] Diagnostic solution DM cannot be empty.")
    elif dm_words > MAX_SOLUTION_DM_WORDS:
        issues.append(
            f"[solution_dm] Exceeds concise engineering limit ({dm_words}/{MAX_SOLUTION_DM_WORDS} words)."
        )

    passed = len(issues) == 0
    return {
        "passed": passed,
        "flagged_phrases": flagged_phrases,
        "issues": issues,
        "char_count": note_len,
        "max_chars": MAX_CONNECTION_NOTE_CHARS,
        "dm_word_count": dm_words,
        "max_dm_words": MAX_SOLUTION_DM_WORDS,
        "score": 100 if passed else max(0, 100 - (len(flagged_phrases) * 22) - (15 if note_len > MAX_CONNECTION_NOTE_CHARS else 0)),
    }


def rewrite_engineering_tone(text: str, max_chars: int | None = None) -> str:
    """Strip hype/revenue sales phrasing and normalize into calm technical prose."""
    cleaned = (text or "").strip()
    for regex, replacement in REWRITE_REPLACEMENTS:
        cleaned = regex.sub(replacement, cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if max_chars and len(cleaned) > max_chars:
        truncated = cleaned[: max_chars - 1].rsplit(" ", 1)[0].rstrip(",;:-")
        cleaned = truncated + "."
    return cleaned
