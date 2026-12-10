"""Authentication for administrative data-provider write operations."""

import secrets

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


def require_admin_write_access(request: Request) -> None:
    settings = get_settings()
    if settings.env.strip().lower() in {"development", "dev", "test", "demo"}:
        return
    expected_key = settings.admin_api_key
    if not expected_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Administrative API access is not configured.",
        )
    provided_key = request.headers.get("X-API-Key", "")
    if not secrets.compare_digest(provided_key, expected_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid administrative API key is required.",
        )
