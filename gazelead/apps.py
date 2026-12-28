"""Django AppConfig for SyncGaze GazeLead."""
import os
from django.apps import AppConfig


class GazeleadConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "gazelead"
    verbose_name = "SyncGaze GazeLead"

    def ready(self):
        # Avoid running bootstrap side effects during static management commands like check.
        if os.environ.get("GAZELEAD_SKIP_BOOTSTRAP") == "1":
            return
        from django.conf import settings

        if not getattr(settings, "GAZELEAD_TEST_MODE", False):
            from gazelead.db import get_db
            from gazelead.catalog import ensure_seed_data

            try:
                db = get_db()
                ensure_seed_data(db)
            except Exception:
                # Allow manage.py commands to continue cleanly if DB isn't ready yet.
                pass

        if getattr(settings, "ENABLE_SCHEDULER", False) and not getattr(
            settings, "GAZELEAD_TEST_MODE", False
        ):
            from gazelead.jobs.scheduler import start_scheduler

            start_scheduler()
