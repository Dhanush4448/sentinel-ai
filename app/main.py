from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.middleware.correlation_id import CorrelationIDMiddleware
from app.routers.health import router as health_router
from app.routers.remediation import router as remediation_router
from core.config.settings import Settings
from core.logging.cloud_logging import setup_logging

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = Settings()
    setup_logging(settings)

    application = FastAPI(
        title="Sentinel-AI",
        version="0.1.0",
    )

    # Allow dashboard frontend origin for browser-based API calls.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.add_middleware(CorrelationIDMiddleware)

    # Routers
    application.include_router(health_router)
    application.include_router(remediation_router)

    @application.on_event("startup")
    async def _startup() -> None:
        logger.info(
            "sentinel_startup",
            extra={"gcp_logging_enabled": settings.gcp_logging_enabled},
        )

    return application


app = create_app()

