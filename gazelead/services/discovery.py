"""Multi-channel live lead discovery: Bing RSS, iTunes App Friction, LinkedIn X-Ray, SerpAPI/Apollo/Proxycurl & CSV batch parser."""
from __future__ import annotations

import csv
import io
import re
from typing import Any
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

import requests

from gazelead.services.crypto_vault import decrypt_secret
from gazelead.services.scanner import normalize_domain, normalize_url

USER_AGENT = (
    "Mozilla/5.0 (compatible; SyncGazeGazeLead/1.0; +https://syncgaze.in)"
)

EXCLUDED_DOMAINS = (
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "wikipedia.org",
    "reddit.com",
    "justdial.com",
    "indiamart.com",
    "bing.com",
    "google.com",
    "glassdoor.com",
    "ambitionbox.com",
)

CURATED_TARGETS: list[dict[str, Any]] = [
    {
        "company_name": "Kaveri Equipment Rentals",
        "company_domain": "kaverirentals.in",
        "website_url": "https://kaverirentals.in",
        "contact_name": "Siddharth Menon",
        "contact_role": "Founder",
        "contact_email": "siddharth@kaverirentals.in",
        "linkedin_url": "https://www.linkedin.com/in/siddharth-menon-kaveri/",
        "geography": "India",
        "industry": "Rentals & Fleet",
        "pillar_hint": "web_apps",
        "notes": "Static booking request form and manual fleet confirmation via phone",
    },
    {
        "company_name": "Harborline Diagnostics",
        "company_domain": "harborlinediagnostics.in",
        "website_url": "https://harborlinediagnostics.in",
        "contact_name": "Dr. Kavita Rao",
        "contact_role": "COO",
        "contact_email": "kavita@harborlinediagnostics.in",
        "linkedin_url": "https://www.linkedin.com/in/kavita-rao-harborline/",
        "geography": "India",
        "industry": "Logistics & SME Operations",
        "pillar_hint": "web_apps",
        "notes": "Multi-branch sample coordination hiring MIS Excel Executive",
    },
    {
        "company_name": "ShieldBridge Insurance Brokers",
        "company_domain": "shieldbridge.in",
        "website_url": "https://shieldbridge.in",
        "contact_name": "Rohan Kulkarni",
        "contact_role": "Director of Operations",
        "contact_email": "rohan@shieldbridge.in",
        "linkedin_url": "https://www.linkedin.com/in/rohan-kulkarni-shieldbridge/",
        "geography": "India",
        "industry": "Insurance & Field Ops",
        "pillar_hint": "mobile_desktop_apps",
        "notes": "Field advisor policy renewals in tier-2 zones with PDF registers",
    },
    {
        "company_name": "OrbitDesk B2B SaaS",
        "company_domain": "orbitdesk.io",
        "website_url": "https://orbitdesk.io",
        "contact_name": "Hannah Patel",
        "contact_role": "VP Product",
        "contact_email": "hannah@orbitdesk.io",
        "linkedin_url": "https://www.linkedin.com/in/hannah-patel-orbitdesk/",
        "geography": "Global",
        "industry": "SaaS & Technology",
        "pillar_hint": "ai_agents",
        "notes": "Static FAQ docs, mailto support, hiring L1 Chat Support Specialist",
    },
    {
        "company_name": "Emirates Fresh Wholesale",
        "company_domain": "emiratesfreshsupply.ae",
        "website_url": "https://emiratesfreshsupply.ae",
        "contact_name": "Faisal Hassan",
        "contact_role": "Operations Director",
        "contact_email": "faisal@emiratesfreshsupply.ae",
        "linkedin_url": "https://www.linkedin.com/in/faisal-hassan-efw/",
        "geography": "Global",
        "industry": "E-Commerce & Distribution",
        "pillar_hint": "automations",
        "notes": "Orders arrive via wa.me WhatsApp link and emailed PDF purchase orders",
    },
    {
        "company_name": "ApexCharge Mobility UK",
        "company_domain": "apexcharge.co.uk",
        "website_url": "https://apexcharge.co.uk",
        "contact_name": "Liam Carter",
        "contact_role": "CTO",
        "contact_email": "liam@apexcharge.co.uk",
        "linkedin_url": "https://www.linkedin.com/in/liam-carter-apexcharge/",
        "geography": "Global",
        "industry": "EV & Hardware Ops",
        "pillar_hint": "mobile_desktop_apps",
        "notes": "Field EV charger station monitoring with legacy mobile experience",
    },
    {
        "company_name": "Pragati Coaching Institutes",
        "company_domain": "pragaticoaching.edu.in",
        "website_url": "https://pragaticoaching.edu.in",
        "contact_name": "Vikas Sharma",
        "contact_role": "Head of Operations",
        "contact_email": "vikas@pragaticoaching.edu.in",
        "linkedin_url": "https://www.linkedin.com/in/vikas-sharma-pragati/",
        "geography": "India",
        "industry": "Education & EdTech",
        "pillar_hint": "web_apps",
        "notes": "Manual exam registration forms and spreadsheet attendance tracking",
    },
    {
        "company_name": "SwiftLedger Wholesale",
        "company_domain": "swiftledger.com",
        "website_url": "https://swiftledger.com",
        "contact_name": "Nadia Brooks",
        "contact_role": "Founder",
        "contact_email": "nadia@swiftledger.com",
        "linkedin_url": "https://www.linkedin.com/in/nadia-brooks-swiftledger/",
        "geography": "Global",
        "industry": "E-Commerce & Distribution",
        "pillar_hint": "automations",
        "notes": "Manual invoice PDF entry and recurring Excel reconciliation",
    },
]


def build_xray_query(
    *,
    geography: str = "Both",
    industry: str = "",
    target_titles: list[str] | None = None,
    pain_focus: str = "",
) -> str:
    """Build a targeted LinkedIn X-Ray search query for India and/or Global buyers."""
    titles = target_titles or ["Founder", "COO", "CTO", "Head of Operations"]
    titles_expr = " OR ".join(f'"{t}"' for t in titles)

    if geography == "India":
        geo_expr = '("Bengaluru" OR "Hyderabad" OR "Mumbai" OR "NCR" OR "Chennai" OR "Andhra Pradesh" OR "India")'
    elif geography == "Global":
        geo_expr = '("United Kingdom" OR "United States" OR "Dubai" OR "UAE" OR "Singapore" OR "Europe")'
    else:
        geo_expr = '("India" OR "UK" OR "US" OR "UAE" OR "Singapore")'

    parts = [f"site:linkedin.com/in ({titles_expr})", geo_expr]
    if industry.strip():
        parts.append(f'"{industry.strip()}"')
    if pain_focus.strip():
        parts.append(f'"{pain_focus.strip()}"')
    return " ".join(parts)


def parse_bing_rss_xml(
    xml_text: str,
    *,
    mode: str = "live_web",
    geography: str = "Both",
    industry: str = "",
    pillar_hint: str = "web_apps",
) -> list[dict[str, Any]]:
    """Parse Bing RSS XML search items into normalized GazeLead discovery candidates."""
    results: list[dict[str, Any]] = []
    seen_domains: set[str] = set()
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return results

    default_geo = geography if geography in ("India", "Global") else "India"
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = (item.findtext("description") or "").strip()
        if not link or not title:
            continue

        if mode == "linkedin_xray" and "linkedin.com/in/" in link.lower():
            parts = [p.strip() for p in re.split(r"\s[-|–]\s", title) if p.strip()]
            person = parts[0] if parts else "Decision Maker"
            role = parts[1] if len(parts) > 1 else "Founder / Operations"
            company = parts[2].replace("LinkedIn", "").strip() if len(parts) > 2 else ""
            if not company:
                company = f"{person.split()[0]} Org"
            slug = re.sub(r"[^a-z0-9]", "", company.lower())[:24] or "prospect"
            geo = "Global" if ("uk" in desc.lower() or "usa" in desc.lower() or "dubai" in desc.lower()) else default_geo
            results.append(
                {
                    "company_name": company[:100],
                    "company_domain": f"{slug}.com",
                    "website_url": "",
                    "contact_name": person[:80],
                    "contact_role": role[:80],
                    "contact_email": "",
                    "linkedin_url": link,
                    "geography": geo,
                    "industry": industry or "SME Operations",
                    "pillar_hint": pillar_hint or "web_apps",
                    "notes": desc[:220],
                    "source": "bing_rss_xray",
                }
            )
            continue

        domain = normalize_domain(link)
        if not domain or domain in seen_domains:
            continue
        if any(bad in domain for bad in EXCLUDED_DOMAINS):
            continue
        if mode != "linkedin_xray" and "linkedin.com" in domain:
            continue
        seen_domains.add(domain)

        clean_company = re.split(r"\s[-|–:]\s", title)[0].strip()[:90]
        if not clean_company:
            clean_company = domain.split(".")[0].replace("-", " ").title()

        geo = "India" if domain.endswith(".in") or "india" in desc.lower() else ("Global" if geography == "Global" else default_geo)
        results.append(
            {
                "company_name": clean_company,
                "company_domain": domain,
                "website_url": normalize_url(f"https://{domain}"),
                "contact_name": "Operations Head",
                "contact_role": "Founder / COO",
                "contact_email": "",
                "linkedin_url": "",
                "geography": geo,
                "industry": industry or ("Logistics & SME Operations" if mode == "manual_jobs" else "Rentals & Fleet"),
                "pillar_hint": "automations" if mode == "manual_jobs" else (pillar_hint or "web_apps"),
                "notes": desc[:220],
                "source": f"bing_rss_{mode}",
            }
        )
        if len(results) >= 8:
            break
    return results


def search_bing_rss(
    query: str,
    *,
    mode: str = "live_web",
    geography: str = "Both",
    industry: str = "",
    pillar_hint: str = "web_apps",
    timeout: int = 6,
) -> list[dict[str, Any]]:
    """Query keyless Bing RSS XML search for live public domains, X-Ray profiles, or manual jobs."""
    try:
        resp = requests.get(
            f"https://www.bing.com/search?q={quote_plus(query)}&format=rss",
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        if resp.status_code != 200 or "<rss" not in resp.text[:400].lower():
            return []
        return parse_bing_rss_xml(
            resp.text,
            mode=mode,
            geography=geography,
            industry=industry,
            pillar_hint=pillar_hint,
        )
    except Exception:
        return []


def parse_itunes_apps_json(
    payload: dict[str, Any],
    *,
    geography: str = "Both",
    industry: str = "",
) -> list[dict[str, Any]]:
    """Parse iTunes App Store public JSON results into mobile-friction leads."""
    out: list[dict[str, Any]] = []
    seen_domains: set[str] = set()
    for row in payload.get("results", []):
        seller = (row.get("sellerName") or row.get("trackName") or "").strip()
        seller_url = (row.get("sellerUrl") or "").strip()
        rating = row.get("averageUserRating")
        count = row.get("userRatingCount") or 0
        if not seller_url:
            continue
        domain = normalize_domain(seller_url)
        if not domain or domain in seen_domains or any(b in domain for b in EXCLUDED_DOMAINS):
            continue
        seen_domains.add(domain)
        rating_str = f"{float(rating):.1f}★ ({count} reviews)" if rating is not None else "Unrated"
        geo = "India" if domain.endswith(".in") else (geography if geography in ("India", "Global") else "Global")
        out.append(
            {
                "company_name": seller[:90],
                "company_domain": domain,
                "website_url": normalize_url(seller_url),
                "contact_name": "Product / Engineering Lead",
                "contact_role": "CTO / Head of Mobile",
                "contact_email": "",
                "linkedin_url": "",
                "geography": geo,
                "industry": industry or "Insurance & Field Ops",
                "pillar_hint": "mobile_desktop_apps",
                "notes": f"App: {row.get('trackName', seller)} · {rating_str}. Check offline sync, crash, and login feedback.",
                "source": "itunes_app_radar",
            }
        )
        if len(out) >= 8:
            break
    return out


def search_itunes_apps(
    term: str,
    *,
    geography: str = "Both",
    industry: str = "",
    timeout: int = 6,
) -> list[dict[str, Any]]:
    country = "in" if geography == "India" else "us"
    try:
        resp = requests.get(
            "https://itunes.apple.com/search",
            params={"term": term, "entity": "software", "country": country, "limit": 10},
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        if resp.status_code != 200:
            return []
        return parse_itunes_apps_json(resp.json(), geography=geography, industry=industry)
    except Exception:
        return []


def _get_integration_secret(db: Any | None, provider_key: str) -> str:
    if db is None:
        return ""
    doc = db["gazelead_integrations"].find_one({"provider_key": provider_key})
    if not doc or not doc.get("api_key_enc"):
        return ""
    try:
        return decrypt_secret(doc["api_key_enc"])
    except Exception:
        return ""


def _try_serpapi_search(db: Any, query: str) -> list[dict[str, Any]]:
    api_key = _get_integration_secret(db, "enrichment_serpapi")
    if not api_key:
        return []
    try:
        resp = requests.get(
            "https://serpapi.com/search.json",
            params={"engine": "google", "q": query, "api_key": api_key, "num": 5},
            timeout=10,
        )
        if resp.status_code != 200:
            return []
        results = []
        for item in resp.json().get("organic_results", [])[:5]:
            link = item.get("link", "")
            title = item.get("title", "")
            snippet = item.get("snippet", "")
            if "linkedin.com/in/" in link:
                person = title.split(" - ")[0].strip() if " - " in title else "Founder"
                company = title.split(" - ")[1].strip() if title.count(" - ") >= 2 else "Prospect Company"
                results.append(
                    {
                        "company_name": company[:80],
                        "company_domain": f"{re.sub(r'[^a-z0-9]', '', company.lower())[:20]}.com",
                        "website_url": "",
                        "contact_name": person[:80],
                        "contact_role": "Decision Maker",
                        "contact_email": "",
                        "linkedin_url": link,
                        "geography": "Global" if "india" not in snippet.lower() else "India",
                        "industry": "Technology",
                        "pillar_hint": "web_apps",
                        "notes": snippet[:220],
                        "source": "serpapi_live",
                    }
                )
        return results
    except Exception:
        return []


def _try_apollo_search(db: Any, *, industry: str, geography: str) -> list[dict[str, Any]]:
    api_key = _get_integration_secret(db, "enrichment_apollo")
    if not api_key:
        return []
    try:
        payload: dict[str, Any] = {
            "page": 1,
            "per_page": 5,
            "person_titles": ["Founder", "COO", "CTO", "Head of Operations"],
        }
        if geography == "India":
            payload["person_locations"] = ["India"]
        if industry:
            payload["q_keywords"] = industry
        resp = requests.post(
            "https://api.apollo.io/v1/mixed_people/search",
            json=payload,
            headers={"X-Api-Key": api_key, "Content-Type": "application/json"},
            timeout=10,
        )
        if resp.status_code != 200:
            return []
        out = []
        for p in resp.json().get("people", [])[:5]:
            org = p.get("organization") or {}
            website = org.get("website_url") or ""
            domain = normalize_domain(website) or f"{re.sub(r'[^a-z0-9]', '', (org.get('name') or 'org').lower())[:20]}.com"
            out.append(
                {
                    "company_name": (org.get("name") or domain)[:90],
                    "company_domain": domain,
                    "website_url": normalize_url(website or domain),
                    "contact_name": f"{p.get('first_name', '')} {p.get('last_name', '')}".strip() or "Decision Maker",
                    "contact_role": p.get("title") or "Founder / COO",
                    "contact_email": p.get("email") or "",
                    "linkedin_url": p.get("linkedin_url") or "",
                    "geography": "India" if (p.get("country") or "").lower() == "india" else "Global",
                    "industry": industry or (org.get("industry") or "SME Operations"),
                    "pillar_hint": "web_apps",
                    "notes": f"Apollo contact ({p.get('city') or p.get('country') or geography})",
                    "source": "apollo_live",
                }
            )
        return out
    except Exception:
        return []


def _try_proxycurl_enrich(db: Any, linkedin_url: str) -> dict[str, Any]:
    """Optional Proxycurl enrichment adapter for direct linkedin.com/in/* profiles."""
    api_key = _get_integration_secret(db, "enrichment_proxycurl")
    if not api_key or "linkedin.com/in/" not in (linkedin_url or "").lower():
        return {}
    try:
        resp = requests.get(
            "https://nubela.co/proxycurl/api/v2/linkedin",
            params={"url": linkedin_url},
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=10,
        )
        if resp.status_code != 200:
            return {}
        data = resp.json()
        return {
            "contact_name": data.get("full_name", ""),
            "contact_role": data.get("occupation", ""),
            "company_name": (data.get("experiences") or [{}])[0].get("company", ""),
        }
    except Exception:
        return {}


def discover_leads(
    *,
    geography: str = "Both",
    industry: str = "",
    pillar_filter: str = "",
    query_keyword: str = "",
    discovery_mode: str = "live_web",
    db: Any | None = None,
) -> dict[str, Any]:
    """Discover real companies, LinkedIn profiles, mobile apps, or manual-ops jobs."""
    xray_query = build_xray_query(
        geography=geography,
        industry=industry,
        pain_focus=query_keyword,
    )

    candidates: list[dict[str, Any]] = []
    source = "syncgaze_benchmark_fallback"
    geo_term = "India" if geography == "India" else ("UK OR UAE OR USA" if geography == "Global" else "India")
    ind_term = industry.strip() or ("car rental" if pillar_filter == "web_apps" else ("wholesale distributor" if pillar_filter == "automations" else ("B2B SaaS support" if pillar_filter == "ai_agents" else "field operations")))
    kw_term = query_keyword.strip()

    # 1. Try paid enrichment adapters first if configured in Admin Vault.
    if db is not None:
        serp_hits = _try_serpapi_search(db, xray_query)
        if serp_hits:
            candidates.extend(serp_hits)
            source = "serpapi_live"
        apollo_hits = _try_apollo_search(db, industry=ind_term, geography=geography)
        if apollo_hits:
            candidates.extend(apollo_hits)
            source = "apollo_live" if source == "syncgaze_benchmark_fallback" else source

    # 2. Keyless live public discovery modes (works out of the box with zero API keys).
    if not candidates:
        if discovery_mode == "app_friction":
            term = " ".join(x for x in (ind_term, kw_term, geography if geography in ("India", "Global") else "") if x)
            live_apps = search_itunes_apps(term, geography=geography, industry=industry)
            if live_apps:
                candidates = live_apps
                source = "itunes_app_radar"
        elif discovery_mode == "linkedin_xray":
            xray_hits = search_bing_rss(
                xray_query,
                mode="linkedin_xray",
                geography=geography,
                industry=industry,
                pillar_hint=pillar_filter or "web_apps",
            )
            if xray_hits:
                candidates = xray_hits
                source = "bing_rss_xray"
        elif discovery_mode == "manual_jobs":
            q = f'("MIS Executive" OR "Data Entry" OR "Excel operator") "{ind_term}" {geo_term} {kw_term}'.strip()
            job_hits = search_bing_rss(
                q,
                mode="manual_jobs",
                geography=geography,
                industry=industry,
                pillar_hint="automations",
            )
            if job_hits:
                candidates = job_hits
                source = "bing_rss_manual_jobs"
        else:
            q = f'"{ind_term}" {geo_term} {kw_term} ("request callback" OR "whatsapp" OR "book now" OR "contact")'.strip()
            web_hits = search_bing_rss(
                q,
                mode="live_web",
                geography=geography,
                industry=industry,
                pillar_hint=pillar_filter or "web_apps",
            )
            if web_hits:
                candidates = web_hits
                source = "bing_rss_live_web"

    # 3. Offline / rate-limit benchmark fallback so the workspace stays usable.
    if not candidates:
        ind_l = industry.strip().lower()
        kw_l = query_keyword.strip().lower()
        for row in CURATED_TARGETS:
            if geography in ("India", "Global") and row["geography"] != geography:
                continue
            if pillar_filter and row["pillar_hint"] != pillar_filter:
                continue
            if ind_l and ind_l not in row["industry"].lower() and ind_l not in row["notes"].lower():
                continue
            if kw_l and kw_l not in f"{row['company_name']} {row['industry']} {row['notes']}".lower():
                continue
            candidates.append(dict(row))
        if not candidates:
            candidates = [
                dict(r) for r in CURATED_TARGETS if geography == "Both" or r["geography"] == geography
            ]

    return {
        "xray_query": xray_query,
        "source": source,
        "discovery_mode": discovery_mode,
        "candidates": candidates,
    }


def parse_batch_import(raw_text: str) -> list[dict[str, str]]:
    """Parse either Sales Navigator/Apollo CSV or newline domain/URL batch lists."""
    text = (raw_text or "").strip()
    if not text:
        return []

    items: list[dict[str, str]] = []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []

    if "," in lines[0] and any(
        h in lines[0].lower() for h in ("company", "domain", "website", "linkedin", "name", "email")
    ):
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            norm = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            website = norm.get("website") or norm.get("domain") or norm.get("company website") or ""
            domain = normalize_domain(website) if website else ""
            company = norm.get("company") or norm.get("company name") or domain or "Imported Company"
            if not domain and company:
                domain = f"{''.join(ch for ch in company.lower() if ch.isalnum())[:24]}.com"
            items.append(
                {
                    "company_name": company[:120],
                    "company_domain": domain,
                    "website_url": normalize_url(website or domain),
                    "contact_name": norm.get("name") or norm.get("contact name") or norm.get("first name") or "Operations Lead",
                    "contact_role": norm.get("title") or norm.get("role") or "Decision Maker",
                    "contact_email": norm.get("email") or "",
                    "linkedin_url": norm.get("linkedin") or norm.get("linkedin url") or "",
                    "geography": norm.get("geography") if norm.get("geography") in ("India", "Global") else "India",
                    "industry": norm.get("industry") or "SME Operations",
                    "notes": norm.get("notes") or norm.get("problem") or "",
                }
            )
        return items

    for ln in lines:
        if "linkedin.com/in/" in ln.lower():
            slug = ln.rstrip("/").split("/")[-1]
            name = slug.replace("-", " ").title()
            items.append(
                {
                    "company_name": f"{name} Org",
                    "company_domain": f"{''.join(ch for ch in slug.lower() if ch.isalnum())[:20]}.com",
                    "website_url": "",
                    "contact_name": name,
                    "contact_role": "Founder / Operations",
                    "contact_email": "",
                    "linkedin_url": ln,
                    "geography": "India",
                    "industry": "SME Operations",
                    "notes": "",
                }
            )
        else:
            domain = normalize_domain(ln)
            if not domain:
                continue
            comp = domain.split(".")[0].replace("-", " ").title()
            items.append(
                {
                    "company_name": comp,
                    "company_domain": domain,
                    "website_url": normalize_url(ln),
                    "contact_name": "Operations Head",
                    "contact_role": "Founder / COO",
                    "contact_email": "",
                    "linkedin_url": "",
                    "geography": "India" if domain.endswith(".in") else "Global",
                    "industry": "SME Operations",
                    "notes": "",
                }
            )
    return items
