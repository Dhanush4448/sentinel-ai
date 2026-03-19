from __future__ import annotations

import logging
from contextvars import ContextVar


correlation_id_var: ContextVar[str | None] = ContextVar("sentinel_correlation_id", default=None)


def set_correlation_id(value: str | None) -> None:
    correlation_id_var.set(value)


def set_correlation_id_scoped(value: str | None):
    """
    Set correlation id and return a token that can be used to reset the context.
    """

    return correlation_id_var.set(value)


class CorrelationIdFilter(logging.Filter):
    """
    Inject `correlation_id` into log records from a request-scoped context variable.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        correlation_id = correlation_id_var.get()
        record.correlation_id = correlation_id
        # For consistent UI/observability naming.
        record.trace_id = correlation_id
        return True


def get_correlation_id_scoped() -> str | None:
    return correlation_id_var.get()

