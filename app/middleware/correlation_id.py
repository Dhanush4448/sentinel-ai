from __future__ import annotations

import logging
import secrets

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger = logging.getLogger(__name__)


class CorrelationIDMiddleware(BaseHTTPMiddleware):
    """
    Attach a correlation id to every request for log correlation.
    """

    async def dispatch(self, request: Request, call_next):
        correlation_id = request.headers.get("X-Correlation-Id") or secrets.token_hex(8)
        request.state.correlation_id = correlation_id
        # Push request-scoped correlation id into logging context.
        from core.logging.context import set_correlation_id_scoped, correlation_id_var

        token = correlation_id_var.set(correlation_id)
        try:
            response = await call_next(request)
        finally:
            # Reset context to avoid leaking between requests.
            correlation_id_var.reset(token)

        response.headers["X-Correlation-Id"] = correlation_id
        return response

