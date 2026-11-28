"""Optional API key auth (X-API-Key). Empty key = open local API."""

from __future__ import annotations

from fastapi import Header, HTTPException, Security
from fastapi.security import APIKeyHeader

from app.config import settings

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(x_api_key: str | None = Security(_api_key_header)) -> None:
    expected = (settings.api_key or "").strip()
    if not expected:
        return
    if not x_api_key or x_api_key.strip() != expected:
        raise HTTPException(
            401,
            "Thiếu hoặc sai X-API-Key. "
            "Đặt key trong Settings API hoặc để trống API_KEY để tắt auth.",
        )
