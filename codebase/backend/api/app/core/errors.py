"""One error shape for every failure: {"error": {"code", "message", "retryable"}} (see docs/api-contracts.md)."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger(__name__)

_CODES = {400: "bad_request", 404: "not_found", 409: "conflict", 422: "invalid_request", 503: "unavailable"}


class ApiError(Exception):
    def __init__(
        self, status: int, message: str, code: str | None = None, retryable: bool = False, details: dict | None = None
    ) -> None:
        super().__init__(message)
        self.status, self.message, self.retryable = status, message, retryable
        self.code = code or _CODES.get(status, "error")
        self.details = details or {}  # extra fields inside "error", e.g. `candidates` of 422 ambiguous_vehicle


def _body(code: str, message: str, retryable: bool, details: dict | None = None) -> dict:
    return {"error": {"code": code, "message": message, "retryable": retryable, **(details or {})}}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(_body(exc.code, exc.message, exc.retryable, exc.details), status_code=exc.status)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(_body(_CODES.get(exc.status_code, "error"), str(exc.detail), False), exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        return JSONResponse(_body("invalid_request", f"{where}: {first.get('msg', 'invalid')}", False), 422)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return JSONResponse(_body("internal", "Something went wrong. Try again.", True), 500)
