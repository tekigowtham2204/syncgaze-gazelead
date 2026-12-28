"""Gunicorn production & local preview config for SyncGaze GazeLead."""
import os

port = os.environ.get("PORT", "8080")
host = os.environ.get("HOST", "127.0.0.1")
bind = f"{host}:{port}"
workers = int(os.environ.get("GUNICORN_WORKERS", "1"))
threads = int(os.environ.get("GUNICORN_THREADS", "4"))
timeout = 120
accesslog = "-"
errorlog = "-"
loglevel = "info"
