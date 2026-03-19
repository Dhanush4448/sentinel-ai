from __future__ import annotations

from functools import lru_cache

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from core.config.settings import Settings
from core.security.jwt import verify_jwt


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


bearer_scheme = HTTPBearer(auto_error=False)


def get_optional_bearer_credentials(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str | None:
    return credentials.credentials if credentials else None


def get_current_subject(
    request: Request,
    token: str | None = Depends(get_optional_bearer_credentials),
) -> str:
    if not token:
        raise HTTPException(status_code=401, detail="Missing Authorization bearer token.")

    settings = get_settings()
    claims = verify_jwt(token=token, settings=settings)
    subject = claims.get("sub")
    if not subject:
        raise HTTPException(status_code=401, detail="Invalid token: missing 'sub'.")

    # Optional: add audit context for downstream tooling.
    request.state.auth_subject = subject
    return subject

