"""Structured logging, unified error responses, and observability helpers."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from platform_app.config import settings

logger = logging.getLogger("learning-platform")

_PLAIN_FORMAT = "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"
_TRUTHY = {"1", "true", "yes", "on"}


def json_logs_enabled() -> bool:
    """True when ``PLATFORM_LOG_JSON`` opts into one JSON object per log line."""
    return os.environ.get("PLATFORM_LOG_JSON", "").strip().lower() in _TRUTHY


class _JsonFormatter(logging.Formatter):
    """Render a log record as a single JSON object (no PII, optional request id)."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = getattr(record, "request_id", None)
        if request_id and request_id != "-":
            payload["request_id"] = request_id
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


class _RequestIdFilter(logging.Filter):
    """Injects ``request_id`` for log records formatted with ``%(request_id)s``."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = "-"
        return True


def _install_log_filter() -> None:
    """Attach the request-id filter to every handler using our format string."""
    handlers = list(logging.getLogger().handlers) + list(logger.handlers)
    for handler in handlers:
        if not any(isinstance(f, _RequestIdFilter) for f in handler.filters):
            handler.addFilter(_RequestIdFilter())


def configure_logging() -> None:
    """Configure root logging: plain text by default, JSON when PLATFORM_LOG_JSON=1."""
    level = logging.DEBUG if settings.debug else logging.INFO
    if json_logs_enabled():
        formatter: logging.Formatter = _JsonFormatter()
    else:
        formatter = logging.Formatter(_PLAIN_FORMAT)
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    logging.basicConfig(level=level, handlers=[handler], force=True)
    _install_log_filter()


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _request_headers(request: Request) -> dict[str, str]:
    rid = _request_id(request)
    return {"X-Request-Id": rid} if rid else {}


def _payload(
    status: int,
    message: str,
    *,
    code: str = "error",
    detail: Any = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "status": status,
        "code": code,
        "message": message,
    }
    if detail is not None:
        body["detail"] = detail
    if request_id:
        body["request_id"] = request_id
    return body


def install_error_handlers(app: FastAPI) -> None:
    """Give every error a consistent, machine-readable JSON shape."""

    @app.exception_handler(StarletteHTTPException)
    async def _http_exc(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            _payload(
                exc.status_code,
                str(exc.detail),
                code="http_error",
                detail=exc.detail,
                request_id=_request_id(request),
            ),
            status_code=exc.status_code,
            headers={**_request_headers(request), **(exc.headers or {})},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            _payload(
                422,
                "Request validation failed",
                code="validation_error",
                detail=json.loads(json.dumps(exc.errors(), default=str)),
                request_id=_request_id(request),
            ),
            status_code=422,
            headers=_request_headers(request),
        )

    @app.exception_handler(KeyError)
    async def _missing_reference(request: Request, exc: KeyError) -> JSONResponse:
        """Turn a vanished referenced record into a 404 instead of a 500.

        Item 77: ``GET /swe-quiz/api/submissions/{id}`` looks the stored
        submission's scenario up in the module's scenario table. If that
        scenario was removed from the content pack the lookup raises KeyError;
        that is a missing resource, not a server fault. Only that read path is
        converted — other KeyErrors stay 500s so real bugs are not masked.
        """
        return await _handle_missing_reference(request, exc)

    async def _handle_missing_reference(request: Request, exc: KeyError) -> JSONResponse:
        if request.method == "GET" and request.url.path.startswith(
            "/swe-quiz/api/submissions/"
        ):
            logger.warning(
                "submission references a scenario that no longer exists (%s)",
                request.url.path,
                extra={"request_id": _request_id(request) or "-"},
            )
            return JSONResponse(
                _payload(
                    404,
                    "Submission not found",
                    code="http_error",
                    detail="Submission not found",
                    request_id=_request_id(request),
                ),
                status_code=404,
                headers=_request_headers(request),
            )
        logger.exception("unhandled KeyError on %s", request.url.path, exc_info=exc)
        return JSONResponse(
            _payload(500, "Internal server error", code="internal_error"),
            status_code=500,
            headers=_request_headers(request),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled error on %s",
            request.url.path,
            exc_info=exc,
            extra={"request_id": _request_id(request) or "-"},
        )
        headers = _request_headers(request)
        if settings.debug:
            return JSONResponse(
                _payload(
                    500,
                    str(exc),
                    code="internal_error",
                    detail=str(exc),
                    request_id=_request_id(request),
                ),
                status_code=500,
                headers=headers,
            )
        return JSONResponse(
            _payload(500, "Internal server error", code="internal_error", request_id=_request_id(request)),
            status_code=500,
            headers=headers,
        )


def log_request(request: Request, status: int, duration_ms: float) -> None:
    logger.info(
        "%s %s -> %s (%.1fms)",
        request.method,
        request.url.path,
        status,
        duration_ms,
        extra={"request_id": _request_id(request) or "-"},
    )


configure_logging()
