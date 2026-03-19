from __future__ import annotations

import logging

from google.cloud.logging_v2 import Client as CloudLoggingClient
from google.cloud.logging_v2.handlers import CloudLoggingHandler
from pythonjsonlogger import jsonlogger

from core.config.settings import Settings
from core.logging.context import CorrelationIdFilter


def setup_logging(settings: Settings) -> None:
    """
    Configure structured logging compatible with GCP Cloud Logging.

    Cloud Logging can ingest JSON logs and also reads severity/trace metadata.
    """

    root = logging.getLogger()

    # Avoid duplicate handlers/filters if the app is reloaded.
    if getattr(root, "_sentinel_configured", False):
        return

    root.addFilter(CorrelationIdFilter())

    root.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))

    # Explicitly include trace_id/correlation_id in the JSON payload so the UI can
    # reliably visualize the remediation "thought process" per request.
    json_formatter = jsonlogger.JsonFormatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s %(trace_id)s %(correlation_id)s"
    )

    if settings.gcp_logging_enabled:
        client = CloudLoggingClient(project=settings.gcp_project_id)
        cloud_handler = CloudLoggingHandler(client=client)
        cloud_handler.setFormatter(json_formatter)
        root.addHandler(cloud_handler)

    # Always keep a local console handler for container logs.
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(json_formatter)
    root.addHandler(console_handler)

    root._sentinel_configured = True  # type: ignore[attr-defined]

