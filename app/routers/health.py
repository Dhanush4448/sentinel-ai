from __future__ import annotations

from fastapi import APIRouter, Response

from app.services.history_service import get_history_repository

router = APIRouter(tags=["health"])


@router.get("/healthz", summary="Health check")
async def healthz() -> dict:
    return {"status": "ok"}


@router.get("/healthz/deps", summary="Dependency readiness check")
async def healthz_deps(response: Response) -> dict:
    repo = get_history_repository()
    repo_ok, repo_detail = await repo.ping()

    dependencies = {
        "history_repository": {
            "healthy": repo_ok,
            "detail": repo_detail,
        }
    }
    all_healthy = all(dep["healthy"] for dep in dependencies.values())
    if not all_healthy:
        response.status_code = 503

    return {
        "status": "ok" if all_healthy else "degraded",
        "dependencies": dependencies,
    }

