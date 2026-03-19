from __future__ import annotations

from abc import ABC, abstractmethod
import asyncio
import logging
from typing import Any

from app.schemas.remediation import RemediationHistoryItem
from core.config.settings import Settings

from sqlalchemy import JSON, Column, DateTime, Integer, MetaData, String, Table, Text, desc, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.sql import func

logger = logging.getLogger(__name__)


def _normalize_database_url(database_url: str) -> str:
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return database_url


class BaseRemediationRepository(ABC):
    @abstractmethod
    async def save(self, item: RemediationHistoryItem) -> RemediationHistoryItem:
        raise NotImplementedError

    @abstractmethod
    async def get_all(self) -> list[RemediationHistoryItem]:
        raise NotImplementedError

    @abstractmethod
    async def get_by_trace_id(self, trace_id: str) -> RemediationHistoryItem | None:
        raise NotImplementedError

    @abstractmethod
    async def update_status(
        self,
        *,
        trace_id: str,
        status: str,
        thought_message: str | None = None,
    ) -> RemediationHistoryItem | None:
        raise NotImplementedError

    @abstractmethod
    async def ping(self) -> tuple[bool, str]:
        """
        Lightweight readiness check.
        Returns (healthy, detail).
        """
        raise NotImplementedError


class InMemoryRemediationRepository(BaseRemediationRepository):
    """
    In-memory repository pattern for remediation history.

    Placeholder for future PostgreSQL/Prisma-backed repository.
    """

    def __init__(self) -> None:
        self._items: list[RemediationHistoryItem] = []
        self._lock = asyncio.Lock()

    async def save(self, item: RemediationHistoryItem) -> RemediationHistoryItem:
        async with self._lock:
            self._items.insert(0, item)
            # Keep memory bounded to avoid unbounded growth in long-running pods.
            self._items = self._items[:1000]
            return item

    async def get_all(self) -> list[RemediationHistoryItem]:
        async with self._lock:
            return list(self._items)

    async def get_by_trace_id(self, trace_id: str) -> RemediationHistoryItem | None:
        async with self._lock:
            for item in self._items:
                if item.trace_id == trace_id:
                    return item
            return None

    async def update_status(
        self,
        *,
        trace_id: str,
        status: str,
        thought_message: str | None = None,
    ) -> RemediationHistoryItem | None:
        async with self._lock:
            for index, existing in enumerate(self._items):
                if existing.trace_id != trace_id:
                    continue
                thought_trace = list(existing.thought_trace)
                if thought_message:
                    thought_trace.append(thought_message)
                updated_payload = existing.model_dump()
                updated_payload["status"] = status
                updated_payload["thought_trace"] = thought_trace
                updated = RemediationHistoryItem.model_validate(updated_payload)
                self._items[index] = updated
                return updated
            return None

    async def ping(self) -> tuple[bool, str]:
        return True, "in-memory repository ready"


class PostgresRemediationRepository(BaseRemediationRepository):
    """
    PostgreSQL repository implementation (async SQLAlchemy Core).
    """

    def __init__(self, database_url: str) -> None:
        self._engine: AsyncEngine = create_async_engine(
            _normalize_database_url(database_url),
            pool_pre_ping=True,
        )
        self._metadata = MetaData()
        self._table = Table(
            "remediation_history",
            self._metadata,
            Column("trace_id", String(128), primary_key=True),
            Column("status", String(32), nullable=False),
            Column("pr_url", Text, nullable=True),
            Column("pr_number", Integer, nullable=True),
            Column("repo_full_name", String(256), nullable=True),
            Column("pull_number", Integer, nullable=True),
            Column("patch_unified_diff", Text, nullable=True),
            Column("thought_trace", JSON, nullable=False),
            Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        )
        self._init_lock = asyncio.Lock()
        self._initialized = False

    async def _ensure_initialized(self) -> None:
        if self._initialized:
            return
        async with self._init_lock:
            if self._initialized:
                return
            async with self._engine.begin() as conn:
                await conn.run_sync(self._metadata.create_all)
            self._initialized = True
            logger.info("history_repository_postgres_ready")

    def _row_to_item(self, row: Any) -> RemediationHistoryItem:
        payload = {
            "trace_id": row.trace_id,
            "status": row.status,
            "pr_url": row.pr_url,
            "pr_number": row.pr_number,
            "repo_full_name": row.repo_full_name,
            "pull_number": row.pull_number,
            "patch_unified_diff": row.patch_unified_diff,
            "thought_trace": row.thought_trace or [],
            "created_at": row.created_at,
        }
        return RemediationHistoryItem.model_validate(payload)

    async def save(self, item: RemediationHistoryItem) -> RemediationHistoryItem:
        await self._ensure_initialized()
        values = item.model_dump()
        async with self._engine.begin() as conn:
            stmt = pg_insert(self._table).values(**values)
            # idempotent upsert by trace_id
            stmt = stmt.on_conflict_do_update(
                index_elements=[self._table.c.trace_id],
                set_=values,
            )
            await conn.execute(stmt)
        return item

    async def get_all(self) -> list[RemediationHistoryItem]:
        await self._ensure_initialized()
        async with self._engine.connect() as conn:
            result = await conn.execute(select(self._table).order_by(desc(self._table.c.created_at)))
            rows = result.fetchall()
        return [self._row_to_item(row) for row in rows]

    async def get_by_trace_id(self, trace_id: str) -> RemediationHistoryItem | None:
        await self._ensure_initialized()
        async with self._engine.connect() as conn:
            result = await conn.execute(select(self._table).where(self._table.c.trace_id == trace_id))
            row = result.first()
        if not row:
            return None
        return self._row_to_item(row)

    async def update_status(
        self,
        *,
        trace_id: str,
        status: str,
        thought_message: str | None = None,
    ) -> RemediationHistoryItem | None:
        current = await self.get_by_trace_id(trace_id)
        if not current:
            return None
        thought_trace = list(current.thought_trace)
        if thought_message:
            thought_trace.append(thought_message)
        updated_payload = current.model_dump()
        updated_payload["status"] = status
        updated_payload["thought_trace"] = thought_trace
        updated = RemediationHistoryItem.model_validate(updated_payload)
        await self.save(updated)
        return updated

    async def ping(self) -> tuple[bool, str]:
        try:
            await self._ensure_initialized()
            async with self._engine.connect() as conn:
                await conn.execute(select(1))
            return True, "postgres repository ready"
        except Exception as e:  # noqa: BLE001
            return False, f"postgres repository not ready: {str(e)[:300]}"


def _build_repository() -> BaseRemediationRepository:
    settings = Settings()
    backend = settings.history_repository_backend.lower().strip()
    if backend == "postgres" and settings.database_url:
        logger.info("history_repository_backend_selected", extra={"backend": "postgres"})
        return PostgresRemediationRepository(settings.database_url)
    logger.info("history_repository_backend_selected", extra={"backend": "memory"})
    return InMemoryRemediationRepository()


_repository: BaseRemediationRepository = _build_repository()


def get_history_repository() -> BaseRemediationRepository:
    return _repository

