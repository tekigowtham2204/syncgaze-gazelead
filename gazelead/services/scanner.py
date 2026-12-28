"""SSRF-safe live website, WhatsApp, portal, AI widget, /careers & Play Store friction crawler."""
from __future__ import annotations

import ipaddress
import json
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
import requests

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 SyncGazeGazeLead/1.0"
)

LINKEDIN_COMPANY_RE = re.compile(
    r"https?://(?:www\.)?linkedin\.com/company/[a-zA-Z0-9._-]+/?", re.IGNORECASE
)
LINKEDIN_PROFILE_RE = re.compile(
    r"https?://(?:www\.)?linkedin\.com/in/[a-zA-Z0-9._%-]+/?", re.IGNORECASE
)
PLAY_STORE_RE = re.compile(
    r"https?://play\.google\.com/store/apps/details\?id=([a-zA-Z0-9._]+)",
    re.IGNORECASE,
)

MANUAL_ROLE_KEYWORDS = (
    ("mis executive", "MIS Excel Executive"),
    ("mis excel", "MIS Excel Executive"),
    ("data entry", "Manual Data Entry Operator"),
    ("excel operator", "Excel Operator"),
    ("back office", "Back Office Coordinator"),
    ("chat support", "L1 Chat Support Specialist"),
    ("booking coordinator", "Booking Coordinator"),
    ("spreadsheet", "Spreadsheet Operations Role"),
)

PLAY_ISSUE_KEYWORDS = (
    "crash",
    "offline",
    "login",
    "slow",
    "otp",
    "bug",
    "sync",
    "freeze",
    "error",
)


class SSRFBlockedError(ValueError):
    """Raised when a target URL resolves to a non-public or disallowed address."""


def normalize_domain(raw_url_or_domain: str) -> str:
    value = (raw_url_or_domain or "").strip()
    if not value:
        return ""
    if "://" not in value:
        value = "https://" + value
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    return host


def normalize_url(raw_url_or_domain: str) -> str:
    value = (raw_url_or_domain or "").strip()
    if not value:
        return ""
    if "://" not in value:
        value = "https://" + value
    return value


def _is_blocked_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_public_url(url: str) -> str:
    """Validate HTTP(S) scheme and confirm every resolved DNS IP is globally routable."""
    normalized = normalize_url(url)
    parsed = urlparse(normalized)
    if parsed.scheme not in ("http", "https"):
        raise SSRFBlockedError(f"Unsupported URL scheme: '{parsed.scheme}'. Use http or https.")
    host = (parsed.hostname or "").strip()
    if not host:
        raise SSRFBlockedError("Missing hostname in URL.")

    lowered = host.lower()
    if lowered in ("localhost", "localhost.localdomain", "metadata.google.internal"):
        raise SSRFBlockedError(f"Blocked internal hostname: {host}")

    try:
        ip_literal = ipaddress.ip_address(host)
        if _is_blocked_ip(ip_literal):
            raise SSRFBlockedError(f"Blocked non-public IP address: {host}")
        return normalized
    except ValueError:
        pass

    try:
        addr_infos = socket.getaddrinfo(
            host, parsed.port or (443 if parsed.scheme == "https" else 80)
        )
    except socket.gaierror as exc:
        raise SSRFBlockedError(f"Could not resolve hostname '{host}': {exc}") from exc

    if not addr_infos:
        raise SSRFBlockedError(f"No DNS records found for hostname: {host}")

    for info in addr_infos:
        ip_str = info[4][0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if _is_blocked_ip(ip_obj):
            raise SSRFBlockedError(
                f"Hostname '{host}' resolved to disallowed non-public IP: {ip_str}"
            )
    return normalized


def _parse_play_store_html(html: str, package_id: str, url: str) -> dict[str, Any]:
    """Extract app name, aggregateRating, ratingCount & friction terms from Play Store HTML."""
    soup = BeautifulSoup(html, "html.parser")
    app_name = ""
    rating: float | None = None
    rating_count: int | None = None

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = (script.string or script.get_text() or "").strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        nodes = data if isinstance(data, list) else [data]
        for node in nodes:
            if not isinstance(node, dict):
                continue
            if not app_name and node.get("name"):
                app_name = str(node["name"])[:120]
            agg = node.get("aggregateRating")
            if isinstance(agg, dict):
                val = agg.get("ratingValue")
                if val is not None:
                    try:
                        rating = round(float(val), 2)
                    except (TypeError, ValueError):
                        pass
                cnt = agg.get("ratingCount") or agg.get("reviewCount")
                if cnt is not None:
                    try:
                        rating_count = int(float(str(cnt).replace(",", "")))
                    except (TypeError, ValueError):
                        pass

    if not app_name and soup.title:
        app_name = soup.title.get_text(" ", strip=True).split(" - Apps")[0][:120]

    # Collect friction terms found inside visible review/page text.
    text_lower = soup.get_text(" ", strip=True).lower()
    issues: list[str] = []
    for kw in PLAY_ISSUE_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}(?:s|ed|ing|es)?\b", text_lower):
            issues.append(kw)
    if rating is not None and rating < 3.6 and not issues:
        issues.append("low user rating")

    return {
        "package_id": package_id,
        "name": app_name or package_id,
        "url": url,
        "rating": rating,
        "rating_count": rating_count,
        "issues": issues[:6],
    }


def inspect_play_store_app(
    play_url_or_pkg: str,
    *,
    html_override: str | None = None,
    timeout: int = 6,
) -> dict[str, Any]:
    """Fetch and parse a Google Play Store app listing safely (SSRF-validated)."""
    raw = (play_url_or_pkg or "").strip()
    if raw.startswith("http"):
        match = PLAY_STORE_RE.search(raw)
        package_id = match.group(1) if match else ""
        target_url = raw
    else:
        package_id = raw
        target_url = f"https://play.google.com/store/apps/details?id={raw}&hl=en_IN"

    if html_override is not None:
        return _parse_play_store_html(html_override, package_id or "app", target_url)

    try:
        safe_url = validate_public_url(target_url)
        resp = requests.get(
            safe_url,
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            allow_redirects=True,
        )
        if resp.url and resp.url != safe_url:
            validate_public_url(resp.url)
        if resp.status_code == 200 and resp.text:
            return _parse_play_store_html(resp.text[:600_000], package_id or "app", safe_url)
    except SSRFBlockedError:
        raise
    except Exception:
        pass

    return {
        "package_id": package_id,
        "name": package_id,
        "url": target_url,
        "rating": None,
        "rating_count": None,
        "issues": [],
    }


def _find_manual_roles(text_lower: str) -> list[str]:
    found: list[str] = []
    for role_kw, label in MANUAL_ROLE_KEYWORDS:
        if role_kw in text_lower and label not in found:
            found.append(label)
    return found


def _extract_signals_from_html(html: str, base_url: str, *, fetch_play_store: bool = False) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    text_lower = soup.get_text(" ", strip=True).lower()
    raw_lower = html.lower()

    links = [a.get("href", "") for a in soup.find_all("a", href=True)]
    links_lower = [href.lower() for href in links]

    has_portal = any(
        kw in href
        for href in links_lower
        for kw in ("/login", "/signin", "/sign-in", "/portal", "/dashboard", "/account", "/app.")
    )
    has_booking_lock = any(
        kw in raw_lower
        for kw in ("calendly.com", "checkout", "razorpay", "stripe.com/pay", "book-now-slot", "slot-availability", "phonepe")
    )

    forms = soup.find_all("form")
    form_text = " ".join(f.get_text(" ", strip=True).lower() for f in forms)
    has_static_form = bool(
        forms
        and any(
            kw in form_text or kw in text_lower
            for kw in (
                "request callback",
                "request a callback",
                "request a quote",
                "get a quote",
                "book a call",
                "contact us",
                "send enquiry",
                "enquire now",
            )
        )
        and not has_booking_lock
    )

    raw_whatsapp_link = any(
        ("wa.me/" in href or "api.whatsapp.com/send" in href)
        for href in links_lower
    )

    has_ai_chat = any(
        kw in raw_lower
        for kw in (
            "intercom",
            "zendesk",
            "drift.com",
            "tidio",
            "crisp.chat",
            "freshchat",
            "tawk.to",
            "botpress",
            "ai-assistant",
            "chat-widget",
        )
    )
    has_faq_heavy = any(
        kw in text_lower
        for kw in ("frequently asked questions", "faq", "help center", "help centre", "documentation", "knowledge base")
    )

    play_match = PLAY_STORE_RE.search(html)
    play_store_app: dict[str, Any] | None = None
    if play_match:
        if fetch_play_store:
            play_store_app = inspect_play_store_app(play_match.group(0))
        else:
            play_store_app = {
                "package_id": play_match.group(1),
                "name": play_match.group(1),
                "url": play_match.group(0),
                "rating": None,
                "rating_count": None,
                "issues": [],
            }
    has_ios_app = any("apps.apple.com" in href for href in links_lower)

    has_pdf_excel_workflows = any(
        any(ext in href for ext in (".pdf", ".xls", ".xlsx", ".csv"))
        for href in links_lower
    )

    hiring_manual_roles = _find_manual_roles(text_lower)

    tech_markers: list[str] = []
    if "wp-content" in raw_lower or "wordpress" in raw_lower:
        tech_markers.append("WordPress")
    if "shopify" in raw_lower:
        tech_markers.append("Shopify")
    if "webflow" in raw_lower:
        tech_markers.append("Webflow")
    if "wix.com" in raw_lower:
        tech_markers.append("Wix")
    if raw_whatsapp_link:
        tech_markers.append("Raw wa.me Link")
    if has_static_form:
        tech_markers.append("Static Callback Form")
    if has_pdf_excel_workflows:
        tech_markers.append("PDF/Excel Downloads")
    if "mailto:" in raw_lower and not has_ai_chat:
        tech_markers.append("mailto Support")
    if play_store_app and play_store_app.get("rating") is not None:
        tech_markers.append(f"Play Store {play_store_app['rating']}★")

    company_links = sorted(set(LINKEDIN_COMPANY_RE.findall(html)))
    profile_links = sorted(set(LINKEDIN_PROFILE_RE.findall(html)))
    title_text = soup.title.get_text(" ", strip=True) if soup.title else ""

    return {
        "scanned_url": base_url,
        "page_title": title_text[:140],
        "has_portal": has_portal,
        "has_booking_lock": has_booking_lock,
        "has_static_form": has_static_form,
        "raw_whatsapp_link": raw_whatsapp_link,
        "has_ai_chat": has_ai_chat,
        "has_faq_heavy": has_faq_heavy,
        "play_store_app": play_store_app,
        "has_ios_app": has_ios_app,
        "has_pdf_excel_workflows": has_pdf_excel_workflows,
        "hiring_manual_roles": hiring_manual_roles,
        "tech_markers": tech_markers,
        "linkedin_company_urls": company_links[:5],
        "linkedin_profile_urls": profile_links[:10],
        "form_count": len(forms),
        "live_fetch_ok": True,
    }


def _heuristic_offline_signals(url: str, industry: str = "", notes: str = "") -> dict[str, Any]:
    """Fallback signal profile when a target site blocks crawlers or network is offline."""
    combined = f"{url} {industry} {notes}".lower()
    is_rental = any(k in combined for k in ("rent", "fleet", "car", "bike", "equipment", "booking"))
    is_field = any(k in combined for k in ("insurance", "field", "agent", "advisor", "nbfc", "ev", "solar", "clinic"))
    is_saas = any(k in combined for k in ("saas", "cloud", "software", "platform", "api", "support", "faq"))
    is_dist = any(k in combined for k in ("wholesale", "supply", "distributor", "d2c", "whatsapp", "po", "invoice"))

    markers = ["Heuristic Signal Profile"]
    if is_dist or "whatsapp" in combined or "wa.me" in combined:
        markers.append("wa.me / Manual Follow-Up")
    if is_rental:
        markers.append("Static Enquiry Flow")
    if is_saas:
        markers.append("Static Docs / FAQ")
    if is_field:
        markers.append("Field Ops Mobile Gap")

    return {
        "scanned_url": url,
        "page_title": "",
        "has_portal": is_saas,
        "has_booking_lock": False,
        "has_static_form": not is_saas or "form" in combined,
        "raw_whatsapp_link": is_dist or is_rental or is_field or "whatsapp" in combined,
        "has_ai_chat": False,
        "has_faq_heavy": is_saas,
        "play_store_app": None,
        "has_ios_app": False,
        "has_pdf_excel_workflows": is_dist or is_field or "excel" in combined or "pdf" in combined,
        "hiring_manual_roles": _find_manual_roles(combined)
        or (
            ["MIS Excel Executive"]
            if ("excel" in combined or "mis" in combined or is_field)
            else (["L1 Chat Support Specialist"] if is_saas else [])
        ),
        "tech_markers": markers,
        "linkedin_company_urls": [],
        "linkedin_profile_urls": [],
        "form_count": 1,
        "live_fetch_ok": False,
    }


def scan_website_signals(
    url: str,
    *,
    industry: str = "",
    notes: str = "",
    html_override: str | None = None,
    timeout: int = 7,
) -> dict[str, Any]:
    """Scan a public website or Google Play Store URL for SyncGaze friction markers.

    Always runs SSRF validation before any outbound HTTP call.
    """
    normalized = normalize_url(url)

    # Direct Play Store URL mode
    if "play.google.com/store/apps/details" in normalized.lower():
        if html_override is None:
            validate_public_url(normalized)
        app_info = inspect_play_store_app(normalized, html_override=html_override, timeout=timeout)
        return {
            "scanned_url": normalized,
            "page_title": app_info.get("name", ""),
            "has_portal": True,
            "has_booking_lock": False,
            "has_static_form": False,
            "raw_whatsapp_link": False,
            "has_ai_chat": False,
            "has_faq_heavy": False,
            "play_store_app": app_info,
            "has_ios_app": False,
            "has_pdf_excel_workflows": False,
            "hiring_manual_roles": [],
            "tech_markers": [
                "Google Play Listing",
                f"Rating: {app_info['rating']}★" if app_info.get("rating") is not None else "Rating Unavailable",
            ],
            "linkedin_company_urls": [],
            "linkedin_profile_urls": [],
            "form_count": 0,
            "live_fetch_ok": True,
        }

    if html_override is not None:
        return _extract_signals_from_html(html_override, normalized, fetch_play_store=False)

    safe_url = validate_public_url(normalized)
    try:
        resp = requests.get(
            safe_url,
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            allow_redirects=True,
        )
        if resp.url and resp.url != safe_url:
            validate_public_url(resp.url)

        if resp.status_code >= 400 or not resp.text:
            signals = _heuristic_offline_signals(safe_url, industry=industry, notes=notes)
            signals["scan_note"] = f"Target returned HTTP {resp.status_code}; applied industry friction heuristics."
            return signals

        signals = _extract_signals_from_html(resp.text[:350_000], resp.url, fetch_play_store=True)

        # Quick enrichment pass on /about, /contact (LinkedIn links) & /careers (manual-ops hiring).
        subpaths = []
        if not signals["linkedin_profile_urls"]:
            subpaths.extend(["/about", "/contact"])
        if not signals["hiring_manual_roles"]:
            subpaths.append("/careers")

        for sub in subpaths:
            sub_url = urljoin(resp.url, sub)
            try:
                validate_public_url(sub_url)
                r2 = requests.get(sub_url, headers={"User-Agent": USER_AGENT}, timeout=3)
                if r2.status_code != 200 or not r2.text:
                    continue
                snippet = r2.text[:160_000]
                if sub in ("/about", "/contact"):
                    found_in = LINKEDIN_PROFILE_RE.findall(snippet)
                    found_co = LINKEDIN_COMPANY_RE.findall(snippet)
                    signals["linkedin_profile_urls"] = sorted(
                        set(signals["linkedin_profile_urls"] + found_in)
                    )[:10]
                    signals["linkedin_company_urls"] = sorted(
                        set(signals["linkedin_company_urls"] + found_co)
                    )[:5]
                if sub == "/careers":
                    career_text = BeautifulSoup(snippet, "html.parser").get_text(" ", strip=True).lower()
                    roles = _find_manual_roles(career_text)
                    signals["hiring_manual_roles"] = sorted(
                        set(signals["hiring_manual_roles"] + roles)
                    )
            except Exception:
                continue
        return signals
    except SSRFBlockedError:
        raise
    except Exception as exc:
        signals = _heuristic_offline_signals(safe_url, industry=industry, notes=notes)
        signals["scan_note"] = f"Live fetch unavailable ({type(exc).__name__}); applied industry friction heuristics."
        return signals
