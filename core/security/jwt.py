from __future__ import annotations

from datetime import datetime, timedelta, timezone

from jose import jwt as jose_jwt

from core.config.settings import Settings


def create_access_token(
    *,
    subject: str,
    settings: Settings,
    expires_minutes: int | None = None,
    additional_claims: dict | None = None,
) -> str:
    """
    Create an RS256-signed JWT.

    The caller must provide `settings.jwt_private_key_pem`.
    """

    if not settings.jwt_private_key_pem:
        raise ValueError("Missing JWT_PRIVATE_KEY_PEM in environment.")

    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=expires_minutes or settings.jwt_access_token_expires_minutes)

    payload: dict = {
        "sub": subject,
        "iss": settings.jwt_issuer,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }

    if settings.jwt_audience:
        payload["aud"] = settings.jwt_audience

    if additional_claims:
        payload.update(additional_claims)

    return jose_jwt.encode(payload, settings.jwt_private_key_pem, algorithm=settings.jwt_algorithm)


def verify_jwt(
    *,
    token: str,
    settings: Settings,
) -> dict:
    """
    Verify an RS256 JWT and return decoded claims.

    The caller must provide `settings.jwt_public_key_pem`.
    """

    if not settings.jwt_public_key_pem:
        raise ValueError("Missing JWT_PUBLIC_KEY_PEM in environment.")

    options = {
        "require": ["exp", "iss", "sub"],
    }

    decode_kwargs: dict = {
        "key": settings.jwt_public_key_pem,
        "algorithms": [settings.jwt_algorithm],
        "options": options,
        "issuer": settings.jwt_issuer,
    }

    if settings.jwt_audience:
        decode_kwargs["audience"] = settings.jwt_audience

    return jose_jwt.decode(token, **decode_kwargs)

