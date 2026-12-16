from __future__ import annotations

from typing import Any, Optional

from fastapi import HTTPException
from fastapi.responses import JSONResponse


DOCS = "https://agentmail.llmworld.net/specs/openapi.json"


def error_body(
    name: str,
    message: str,
    *,
    code: Optional[str] = None,
    fix: Optional[str] = None,
    docs: str = DOCS,
    extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": name,
        "message": message,
        "docs": docs,
    }
    if code is not None:
        body["code"] = code
    if fix is not None:
        body["fix"] = fix
    if extra:
        body.update(extra)
    return body


def raise_error(
    status: int,
    name: str,
    message: str,
    *,
    code: Optional[str] = None,
    fix: Optional[str] = None,
    extra: Optional[dict[str, Any]] = None,
) -> None:
    raise HTTPException(
        status_code=status,
        detail=error_body(name, message, code=code, fix=fix, extra=extra),
    )


def not_implemented(feature: str) -> JSONResponse:
    return JSONResponse(
        status_code=501,
        content=error_body(
            "not_implemented",
            f"{feature} is not implemented yet on llmworld",
            code="not_implemented",
            fix="Check API.md /compat/status GA phase; retry after the feature is marked GA",
        ),
        headers={"Retry-After": "86400"},
    )


def http_error_handler(_request, exc: HTTPException):
    detail = exc.detail
    if isinstance(detail, dict) and "name" in detail and "message" in detail:
        return JSONResponse(status_code=exc.status_code, content=detail)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(
            "http_error",
            str(detail),
            code=str(exc.status_code),
        ),
    )
