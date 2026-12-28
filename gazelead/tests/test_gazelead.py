"""Comprehensive test suite for SyncGaze GazeLead (20 tests covering all plan items)."""
from __future__ import annotations

import io
import json
import zipfile

from django.test import Client, SimpleTestCase

from gazelead.catalog import ensure_seed_data
from gazelead.db import reset_test_db
from gazelead.jobs.scheduler import assign_daily_rep_batches, run_five_day_smtp_fallback
from gazelead.services.crypto_vault import decrypt_secret, encrypt_secret, mask_secret
from gazelead.services.diagnostics import classify_pillar_and_proof
from gazelead.services.discovery import (
    parse_batch_import,
    parse_bing_rss_xml,
    parse_itunes_apps_json,
)
from gazelead.services.dispatcher import consume_quota, sign_payload
from gazelead.services.linter import lint_sequence, rewrite_engineering_tone
from gazelead.services.scanner import (
    SSRFBlockedError,
    inspect_play_store_app,
    scan_website_signals,
    validate_public_url,
)


class GazeLeadCoreTests(SimpleTestCase):
    def setUp(self):
        self.db = reset_test_db()
        ensure_seed_data(self.db)
        self.client = Client()

    def test_ssrf_blocks_loopback_private_and_metadata_ips(self):
        for bad in (
            "http://127.0.0.1:8080/secret",
            "http://localhost/admin",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.5/internal",
            "http://192.168.1.10/router",
            "file:///etc/passwd",
        ):
            with self.assertRaises(SSRFBlockedError):
                validate_public_url(bad)

    def test_html_signal_scanner_extracts_wa_form_and_linkedin(self):
        sample_html = """
        <html>
          <head><title>Apex Rentals</title></head>
          <body>
            <form><button>Request Callback</button></form>
            <a href="https://wa.me/919876543210">Chat on WhatsApp</a>
            <a href="/brochure.pdf">Download Brochure</a>
            <a href="https://www.linkedin.com/in/apex-founder/">Founder</a>
            <p>Hiring MIS Executive and Data Entry</p>
          </body>
        </html>
        """
        sig = scan_website_signals("https://apexrentals.in", html_override=sample_html)
        self.assertTrue(sig["raw_whatsapp_link"])
        self.assertTrue(sig["has_static_form"])
        self.assertTrue(sig["has_pdf_excel_workflows"])
        self.assertIn("https://www.linkedin.com/in/apex-founder/", sig["linkedin_profile_urls"])
        self.assertIn("MIS Excel Executive", sig["hiring_manual_roles"])

    def test_play_store_json_ld_parser_extracts_rating_and_issues(self):
        fake_play_html = """
        <html>
          <head>
            <title>FieldOps Tracker - Apps on Google Play</title>
            <script type="application/ld+json">
              {"name": "FieldOps Tracker", "aggregateRating": {"ratingValue": "2.9", "ratingCount": "1420"}}
            </script>
          </head>
          <body>
            <p>Users report frequent crash on login and offline sync bug after update.</p>
          </body>
        </html>
        """
        info = inspect_play_store_app(
            "https://play.google.com/store/apps/details?id=com.example.fieldops",
            html_override=fake_play_html,
        )
        self.assertEqual(info["package_id"], "com.example.fieldops")
        self.assertEqual(info["name"], "FieldOps Tracker")
        self.assertEqual(info["rating"], 2.9)
        self.assertEqual(info["rating_count"], 1420)
        self.assertIn("crash", info["issues"])
        self.assertIn("offline", info["issues"])
        self.assertIn("login", info["issues"])

    def test_direct_play_store_scan_classifies_mobile_pillar(self):
        fake_play_html = """
        <html>
          <head>
            <script type="application/ld+json">
              {"name": "FleetGo Driver", "aggregateRating": {"ratingValue": "2.6", "ratingCount": "880"}}
            </script>
          </head>
          <body>Slow OTP login and offline sync failure.</body>
        </html>
        """
        resp = self.client.post(
            "/api/scan/",
            data=json.dumps(
                {
                    "company_name": "FleetGo India",
                    "website_url": "https://play.google.com/store/apps/details?id=in.fleetgo.driver",
                    "industry": "EV & Hardware Ops",
                    "html_override": fake_play_html,
                    "save": False,
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        preview = resp.json()["preview"]
        self.assertEqual(preview["pillar"], "mobile_desktop_apps")
        self.assertIn("2.6", preview["detected_symptom"])

    def test_bing_rss_parser_web_and_xray_modes(self):
        web_xml = """<?xml version="1.0" encoding="utf-8"?>
        <rss version="2.0"><channel>
          <item><title>Deccan Cabs - Best Car Rentals Hyderabad</title><link>https://deccancabs.in/book</link><description>Book on WhatsApp</description></item>
          <item><title>Justdial listing</title><link>https://www.justdial.com/foo</link><description>Directory</description></item>
        </channel></rss>"""
        web_hits = parse_bing_rss_xml(web_xml, mode="live_web", geography="India", industry="Rentals & Fleet")
        self.assertEqual(len(web_hits), 1)
        self.assertEqual(web_hits[0]["company_domain"], "deccancabs.in")
        self.assertEqual(web_hits[0]["geography"], "India")

        xray_xml = """<?xml version="1.0" encoding="utf-8"?>
        <rss version="2.0"><channel>
          <item><title>Priya Menon - COO - Harbor Logistics | LinkedIn</title><link>https://www.linkedin.com/in/priya-menon-harbor/</link><description>COO at Harbor Logistics India</description></item>
        </channel></rss>"""
        xray_hits = parse_bing_rss_xml(xray_xml, mode="linkedin_xray", geography="India", industry="Logistics & SME Operations")
        self.assertEqual(len(xray_hits), 1)
        self.assertEqual(xray_hits[0]["contact_name"], "Priya Menon")
        self.assertEqual(xray_hits[0]["linkedin_url"], "https://www.linkedin.com/in/priya-menon-harbor/")

    def test_itunes_apps_json_parser(self):
        payload = {
            "results": [
                {
                    "trackName": "QuickRent Fleet",
                    "sellerName": "QuickRent Systems",
                    "sellerUrl": "https://quickrent.in",
                    "averageUserRating": 2.7,
                    "userRatingCount": 310,
                }
            ]
        }
        apps = parse_itunes_apps_json(payload, geography="India", industry="Rentals & Fleet")
        self.assertEqual(len(apps), 1)
        self.assertEqual(apps[0]["company_domain"], "quickrent.in")
        self.assertEqual(apps[0]["pillar_hint"], "mobile_desktop_apps")
        self.assertIn("2.7★", apps[0]["notes"])

    def test_csv_batch_parser(self):
        csv_text = "company,domain,name,role,geography,industry,notes\nSunrise Ops,sunriseops.in,Vikram Nair,COO,India,Logistics & SME Operations,Excel MIS"
        rows = parse_batch_import(csv_text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["company_domain"], "sunriseops.in")
        self.assertEqual(rows[0]["contact_name"], "Vikram Nair")

    def test_four_pillar_classifier_and_syncgaze_proof_matching(self):
        web_p, web_cs, _ = classify_pillar_and_proof(
            industry="Rentals & Fleet",
            signals={"has_static_form": True, "has_booking_lock": False, "has_portal": False},
        )
        self.assertEqual(web_p, "web_apps")
        self.assertEqual(web_cs, "pj_car_rentals")

        mob_p, mob_cs, _ = classify_pillar_and_proof(
            industry="Insurance & Field Ops",
            signals={"play_store_app": {"rating": 2.8, "issues": ["offline sync"]}},
        )
        self.assertEqual(mob_p, "mobile_desktop_apps")
        self.assertEqual(mob_cs, "bimasaarthi")

        ai_p, ai_cs, _ = classify_pillar_and_proof(
            industry="B2B SaaS & Support",
            signals={"has_portal": True, "has_faq_heavy": True, "has_ai_chat": False},
        )
        self.assertEqual(ai_p, "ai_agents")
        self.assertEqual(ai_cs, "syncgaze_mcp")

        auto_p, auto_cs, _ = classify_pillar_and_proof(
            industry="Wholesale Distributor",
            signals={"raw_whatsapp_link": True, "has_pdf_excel_workflows": True, "has_portal": True},
        )
        self.assertEqual(auto_p, "automations")
        self.assertEqual(auto_cs, "spliqo")

    def test_anti_hype_linter_blocks_revenue_cliches_and_rewrites(self):
        bad_note = "We can boost revenue and 3x sales with our affordable dev team on a quick 15-min call!"
        rep = lint_sequence(bad_note, "Guaranteed results and ROI skyrocket!")
        self.assertFalse(rep["passed"])
        self.assertTrue(len(rep["flagged_phrases"]) >= 4)

        over_note = "Hi " + ("workflow " * 45)
        rep2 = lint_sequence(over_note, "Short calm engineering fix.")
        self.assertFalse(rep2["passed"])

        cleaned_note = rewrite_engineering_tone(bad_note, max_chars=275)
        cleaned_dm = rewrite_engineering_tone("We remove manual bottlenecks with a clean workflow architecture.")
        rep_clean = lint_sequence(cleaned_note, cleaned_dm)
        self.assertTrue(rep_clean["passed"], msg=str(rep_clean))

    def test_aes_256_gcm_crypto_vault_roundtrip(self):
        secret = "sk-syncgaze-live-test-token-9988"
        enc = encrypt_secret(secret)
        self.assertTrue(enc.startswith("enc:v1:"))
        self.assertNotIn(secret, enc)
        self.assertEqual(decrypt_secret(enc), secret)
        self.assertIn("••••", mask_secret(enc))

    def test_integrations_include_apollo_and_proxycurl(self):
        r = self.client.get("/api/integrations/")
        self.assertEqual(r.status_code, 200)
        keys = {i["provider_key"] for i in r.json()["integrations"]}
        self.assertTrue({"enrichment_serpapi", "enrichment_apollo", "enrichment_proxycurl", "linkedin_webhook", "mail_syncgaze_smtp"}.issubset(keys))

    def test_rbac_blocks_rep_from_approving_and_integrations(self):
        sw = self.client.post(
            "/api/auth/switch-actor/",
            data=json.dumps({"user_id": "aarav_intern"}),
            content_type="application/json",
        )
        self.assertEqual(sw.status_code, 200)

        lead = self.db["gazelead_leads"].find_one({"status": "pending_approval"})
        r_app = self.client.post(
            f"/api/leads/{lead['_id']}/approve/",
            data=json.dumps({}),
            content_type="application/json",
        )
        self.assertEqual(r_app.status_code, 403)
        self.assertEqual(self.client.get("/api/integrations/").status_code, 403)
        self.assertEqual(self.client.post("/api/jobs/assign-daily-batches/").status_code, 403)

        self.client.post(
            "/api/auth/switch-actor/",
            data=json.dumps({"user_id": "gowtham_teki"}),
            content_type="application/json",
        )
        r_app_ok = self.client.post(
            f"/api/leads/{lead['_id']}/approve/",
            data=json.dumps({"assigned_to_id": "appikonda_sai"}),
            content_type="application/json",
        )
        self.assertEqual(r_app_ok.status_code, 200)
        self.assertEqual(r_app_ok.json()["lead"]["status"], "approved")

    def test_contact_editing_and_status_progression(self):
        lead = self.db["gazelead_leads"].find_one({"status": "approved"})
        r_edit = self.client.post(
            f"/api/leads/{lead['_id']}/update-copy/",
            data=json.dumps(
                {
                    "contact_name": "Karthik R.",
                    "contact_role": "CEO",
                    "contact_email": "karthik.ceo@deccandrivefleet.in",
                    "linkedin_url": "https://www.linkedin.com/in/karthik-ceo/",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(r_edit.status_code, 200)
        updated = r_edit.json()["lead"]
        self.assertEqual(updated["contact_name"], "Karthik R.")
        self.assertEqual(updated["linkedin_url"], "https://www.linkedin.com/in/karthik-ceo/")

        r_st = self.client.post(
            f"/api/leads/{lead['_id']}/status/",
            data=json.dumps({"status": "discovery_booked"}),
            content_type="application/json",
        )
        self.assertEqual(r_st.status_code, 200)
        self.assertEqual(r_st.json()["lead"]["status"], "discovery_booked")

    def test_public_blueprint_renders_and_increments_view_counter(self):
        lead = self.db["gazelead_leads"].find_one({"status": "approved"})
        slug = lead["blueprint_slug"]
        before = int(self.db["gazelead_blueprints"].find_one({"slug": slug})["view_count"])

        resp = self.client.get(f"/blueprint/{slug}/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, lead["company_name"])
        self.assertContains(resp, "SyncGaze Engineering")

        after = int(self.db["gazelead_blueprints"].find_one({"slug": slug})["view_count"])
        self.assertEqual(after, before + 1)
        refreshed = self.db["gazelead_leads"].find_one({"_id": lead["_id"]})
        self.assertEqual(refreshed["status"], "blueprint_viewed")

    def test_daily_ist_quota_caps_connections_at_25(self):
        for _ in range(25):
            ok, _, _ = consume_quota(self.db, "gowtham_teki", kind="connection")
            self.assertTrue(ok)
        ok_26, quota, err = consume_quota(self.db, "gowtham_teki", kind="connection")
        self.assertFalse(ok_26)
        self.assertIn("25/25", err)
        self.assertEqual(quota["connections_sent_count"], 25)

    def test_assign_daily_rep_batches_distributes_approved_leads(self):
        res = assign_daily_rep_batches(self.db)
        self.assertGreaterEqual(res["assigned_count"], 1)
        assigned_ids = {a["assigned_to_id"] for a in res["assignments"]}
        self.assertTrue(assigned_ids.issubset({"aarav_intern", "priya_intern"}))

    def test_five_day_smtp_fallback_queues_unaccepted_leads(self):
        res = run_five_day_smtp_fallback(self.db, base_url="http://localhost:8080")
        self.assertGreaterEqual(res["queued_count"], 1)
        self.assertIn("GulfSupply Wholesale", res["companies"])
        self.assertGreaterEqual(self.db["gazelead_outbox"].count_documents({"channel": "syncgaze_mail_smtp"}), 1)

    def test_inbound_webhook_requires_valid_hmac_signature(self):
        lead = self.db["gazelead_leads"].find_one({"status": "connection_sent"})
        payload = json.dumps({"event": "invite_accepted", "lead_id": str(lead["_id"])}).encode("utf-8")

        bad = self.client.post(
            "/api/webhooks/linkedin-event/",
            data=payload,
            content_type="application/json",
            HTTP_X_SYNCGAZE_SIGNATURE="sha256=invalid",
        )
        self.assertEqual(bad.status_code, 401)

        sig = sign_payload("syncgaze-webhook-dev-secret", payload)
        good = self.client.post(
            "/api/webhooks/linkedin-event/",
            data=payload,
            content_type="application/json",
            HTTP_X_SYNCGAZE_SIGNATURE=f"sha256={sig}",
        )
        self.assertEqual(good.status_code, 200)
        self.assertEqual(good.json()["new_status"], "accepted")

    def test_modular_partials_favicon_and_extension_zip(self):
        self.assertEqual(self.client.get("/favicon.ico").status_code, 200)
        for sec in ("queue", "scanner", "composer", "playbooks", "integrations", "audit_logs"):
            pr = self.client.get(f"/partials/{sec}/")
            self.assertEqual(pr.status_code, 200, msg=f"Partial {sec} failed")

        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertContains(home, "SyncGaze GazeLead")
        self.assertContains(home, "copilot-drawer")

        zresp = self.client.get("/api/extension.zip")
        self.assertEqual(zresp.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(zresp.content), "r") as zf:
            names = set(zf.namelist())
            self.assertTrue({"manifest.json", "popup.html", "popup.js", "content.js"}.issubset(names))
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            self.assertEqual(manifest["manifest_version"], 3)
            self.assertIn("storage", manifest["permissions"])
            self.assertIn("https://www.linkedin.com/in/*", manifest["host_permissions"])

    def test_extension_team_cors_match_and_quick_scan(self):
        t_resp = self.client.get("/api/extension/team")
        self.assertEqual(t_resp.status_code, 200)
        self.assertEqual(t_resp["Access-Control-Allow-Origin"], "*")
        self.assertGreaterEqual(len(t_resp.json()["team"]), 4)

        opt = self.client.options("/api/extension/match")
        self.assertEqual(opt.status_code, 204)
        self.assertEqual(opt["Access-Control-Allow-Origin"], "*")

        scan_resp = self.client.post(
            "/api/extension/quick-scan",
            data=json.dumps(
                {
                    "company_name": "Demo Fleet India",
                    "website_url": "https://demofleetindia.in",
                    "contact_name": "Arjun Mehta",
                    "geography": "India",
                    "industry": "Rentals & Fleet",
                    "linkedin_url": "https://www.linkedin.com/in/arjun-mehta-demo/",
                    "html_override": "<form>Request Callback</form>",
                }
            ),
            content_type="application/json",
            HTTP_X_GAZELEAD_ACTOR="aarav_intern",
        )
        self.assertEqual(scan_resp.status_code, 200)
        self.assertEqual(scan_resp["Access-Control-Allow-Origin"], "*")
        self.assertTrue(scan_resp.json()["lead"]["lint_report"]["passed"])

        mresp = self.client.get("/api/extension/match?url=https://www.linkedin.com/in/arjun-mehta-demo/")
        self.assertEqual(mresp.status_code, 200)
        self.assertEqual(mresp["Access-Control-Allow-Origin"], "*")
        self.assertTrue(mresp.json()["matched"])
        self.assertEqual(mresp.json()["lead"]["company_name"], "Demo Fleet India")
