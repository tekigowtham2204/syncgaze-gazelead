"""URL map for SyncGaze GazeLead (ready to mount at root or under workspace/gazelead/)."""
from django.urls import path

from gazelead.views import api, dashboard, public_blueprint

urlpatterns = [
    path("", dashboard.workspace_view, name="gazelead_workspace"),
    path("favicon.ico", dashboard.favicon_view, name="gazelead_favicon"),
    path("partials/<str:section>/", dashboard.partial_section_view, name="gazelead_partial"),
    path("blueprint/<slug:slug>/", public_blueprint.public_blueprint_view, name="gazelead_blueprint"),
    # Workspace & Auth API
    path("api/state/", api.api_state, name="api_state"),
    path("api/auth/switch-actor/", api.api_switch_actor, name="api_switch_actor"),
    # Scanner & Discovery API
    path("api/scan/", api.api_scan, name="api_scan"),
    path("api/discover/", api.api_discover, name="api_discover"),
    # Lead Pipeline & Approval API
    path("api/leads/<str:lead_id>/update-copy/", api.api_update_copy, name="api_update_copy"),
    path("api/leads/<str:lead_id>/submit-approval/", api.api_submit_approval, name="api_submit_approval"),
    path("api/leads/<str:lead_id>/approve/", api.api_approve_lead, name="api_approve_lead"),
    path("api/leads/bulk-approve/", api.api_bulk_approve, name="api_bulk_approve"),
    path("api/leads/<str:lead_id>/status/", api.api_update_status, name="api_update_status"),
    path("api/leads/<str:lead_id>/dispatch/", api.api_dispatch, name="api_dispatch"),
    # Playbooks, Integrations & Scheduler Jobs
    path("api/playbooks/", api.api_create_playbook, name="api_create_playbook"),
    path("api/integrations/", api.api_integrations, name="api_integrations"),
    path("api/jobs/run-5day-fallback/", api.api_run_fallback_job, name="api_run_fallback_job"),
    path("api/jobs/assign-daily-batches/", api.api_run_daily_batch_job, name="api_run_daily_batch_job"),
    # Webhooks & Chrome Companion Extension
    path("api/webhooks/linkedin-event/", api.api_inbound_linkedin_webhook, name="api_inbound_webhook"),
    path("api/extension/team", api.api_extension_team, name="api_extension_team"),
    path("api/extension/match", api.api_extension_match, name="api_extension_match"),
    path("api/extension/mark-sent", api.api_extension_mark_sent, name="api_extension_mark_sent"),
    path("api/extension/quick-scan", api.api_extension_quick_scan, name="api_extension_quick_scan"),
    path("api/extension.zip", api.api_extension_zip, name="api_extension_zip"),
]
