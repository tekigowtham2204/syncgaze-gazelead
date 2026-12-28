"""Root URL routing for SyncGaze GazeLead."""
from django.urls import include, path

urlpatterns = [
    path("", include("gazelead.urls")),
]
