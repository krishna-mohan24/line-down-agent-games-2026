"""HTTP client for the backend REST API (`/api/knowledge/...`, `/api/graph/...`, `/api/contracts/...`,
`/api/notices`, `/api/activity`, see codebase/docs/api-contracts.md).

* One shared `httpx.AsyncClient` (connection pooling), created lazily and closed at app shutdown.
* Timeouts on every call; 2 retries with exponential backoff on connect/read errors and 5xx/429 responses. Every call
  here is read-only (POST /api/graph/exposure and /api/knowledge/search only compute) or idempotent (POST
  /api/documents/{id}/proposals replaces the document's undecided batch; POST /api/notices is idempotent on its
  `idempotency_key`), so retries are safe.
* Returns typed results; raises `BackendError` with a code the agent tools turn into actionable messages.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Literal
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.auth import mint_token
from app.core.config import get_settings
from app.core.logging import log_event

RETRIES = 2
BACKOFF_S = 0.4


class BackendError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status: int | None = None,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.retryable = retryable
        self.details = details or {}  # extra fields of the error body, e.g. `candidates` of 422 ambiguous_vehicle


class SearchHit(BaseModel):
    chunk_id: str
    article_id: str
    slug: str
    title: str
    source_url: str | None = None
    content: str
    score: float


class SearchResponse(BaseModel):
    query: str
    results: list[SearchHit] = Field(default_factory=list)


class Article(BaseModel):
    id: str
    slug: str
    title: str
    source_url: str | None = None
    tags: list[str] = Field(default_factory=list)
    body: str = ""
    updated_at: str | None = None


Verdict = Literal["exposed", "cannot_rule_out", "not_exposed"]
EntityKind = Literal["site", "company", "part", "vehicle"]


class ExposureResult(BaseModel):
    """Response of POST /api/graph/exposure. Checked for its shape, then passed on unchanged (extra fields kept):
    the tool returns it verbatim, and the UI's exposure card shows it."""

    model_config = ConfigDict(extra="allow")

    site: dict[str, Any]
    vehicle: dict[str, Any] | None = None
    verdict: Verdict
    paths: list[dict[str, Any]] = Field(default_factory=list)
    unknowns: list[dict[str, Any]] = Field(default_factory=list)  # the shortlist, most urgent first
    unknowns_total: int | None = None  # all suppliers with no records (absent from an older backend)
    checked_vehicles: list[dict[str, Any]] = Field(default_factory=list)


class RunwayResult(BaseModel):
    """Response of GET /api/erp/runway (BR5, BR6). Checked for its shape, then passed on unchanged (extra fields
    kept): the tool returns it verbatim, and the UI's runway card shows it."""

    model_config = ConfigDict(extra="allow")

    vehicle: str | None = None
    site: str | None = None
    unit: str
    parts: list[dict[str, Any]] = Field(default_factory=list)
    line: dict[str, Any] | None = None
    revenue_weekly_usd: float | None = None
    excludes: str | None = None
    note: str | None = None


class DocumentMeta(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    filename: str | None = None
    mime: str | None = None
    page_count: int = Field(ge=0)


class EntityMatch(BaseModel):
    id: str
    name: str
    score: float


class Resolution(BaseModel):
    q: str
    matches: list[EntityMatch] = Field(default_factory=list)


class ClauseResult(BaseModel):
    """Response of GET /api/contracts/clauses: `items` empty means no clause covers it (F5). Extra fields kept."""

    model_config = ConfigDict(extra="allow")

    contract: dict[str, Any] | None = None
    match: str = "none"
    items: list[dict[str, Any]] = Field(default_factory=list)


class BackendClient:
    def __init__(
        self,
        base_url: str,
        *,
        timeout_s: float = 10.0,
        password: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._password = password  # APP_PASSWORD: signs a short-lived Bearer token per request (the backend's gate)
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_s, connect=min(5.0, timeout_s)),
            headers={"User-Agent": "ag-agents/0.1"},
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _auth_headers(self) -> dict[str, str]:
        # Minted per request (one HMAC), so a token never expires in the middle of a long agent run.
        return {"Authorization": f"Bearer {mint_token(self._password, 300)}"} if self._password else {}

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        last_error: BackendError | None = None
        for attempt in range(RETRIES + 1):
            started = time.perf_counter()
            try:
                response = await self._client.request(method, path, headers=self._auth_headers(), **kwargs)
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError) as exc:
                last_error = BackendError(
                    "backend_unavailable", f"Backend not reachable: {type(exc).__name__}", None, retryable=True
                )
            else:
                log_event(
                    "backend_call",
                    method=method,
                    path=path,
                    status=response.status_code,
                    latency_ms=int((time.perf_counter() - started) * 1000),
                    attempt=attempt + 1,
                )
                if response.status_code < 400:
                    return response
                retryable = response.status_code >= 500 or response.status_code == 429
                last_error = BackendError(
                    _error_code(response),
                    _error_message(response),
                    response.status_code,
                    retryable,
                    _error_details(response),
                )
                if not retryable:
                    raise last_error
            if attempt < RETRIES:
                await asyncio.sleep(BACKOFF_S * (2**attempt))
        assert last_error is not None
        log_event("backend_call_failed", level=logging.WARNING, path=path, code=last_error.code)
        raise last_error

    async def search(self, query: str, top_k: int = 5, min_score: float | None = None) -> SearchResponse:
        body: dict[str, Any] = {"query": query, "top_k": top_k}
        if min_score is not None:
            body["min_score"] = min_score
        response = await self._request("POST", "/api/knowledge/search", json=body)
        return SearchResponse.model_validate(response.json())

    async def get_article(self, id_or_slug: str) -> Article:
        response = await self._request("GET", f"/api/knowledge/articles/{quote(id_or_slug, safe='')}")
        return Article.model_validate(response.json())

    async def trace_exposure(self, site: str, vehicle: str | None = None, max_depth: int = 6) -> ExposureResult:
        """POST /api/graph/exposure: the rule-decided verdict (BR1), paths with evidence (BR2) and unknowns."""
        body = {"site": site, "vehicle": vehicle, "max_depth": max_depth}
        response = await self._request("POST", "/api/graph/exposure", json=body)
        try:
            return ExposureResult.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise BackendError("invalid_response", "The exposure service returned an unexpected answer.") from exc

    async def runway(self, vehicle: str, site: str, line: str | None = None) -> RunwayResult:
        """GET /api/erp/runway: production days until the line stops, per part, and weekly revenue at risk."""
        params = {"vehicle": vehicle, "site": site, **({"line": line} if line else {})}
        response = await self._request("GET", "/api/erp/runway", params=params)
        try:
            return RunwayResult.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise BackendError("invalid_response", "The runway service returned an unexpected answer.") from exc

    async def get_document(self, document_id: str) -> DocumentMeta:
        """GET /api/documents/{id}: filename, mime and page count of an uploaded document."""
        response = await self._request("GET", f"/api/documents/{quote(document_id, safe='')}")
        return DocumentMeta.model_validate(response.json())

    async def get_page_png(self, document_id: str, page_no: int) -> bytes:
        """GET /api/documents/{id}/pages/{n}: page n (1-based) as PNG bytes."""
        response = await self._request("GET", f"/api/documents/{quote(document_id, safe='')}/pages/{int(page_no)}")
        return response.content

    async def post_proposals(self, document_id: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """POST /api/documents/{id}/proposals: replaces the document's undecided proposals with this batch (1-50), so
        a retry never duplicates them. Returns the stored proposals with their ids."""
        response = await self._request(
            "POST", f"/api/documents/{quote(document_id, safe='')}/proposals", json={"items": items}
        )
        return list(response.json().get("items", []))

    async def post_activity(self, session_id: str, message_id: str, calls: list[dict[str, Any]]) -> None:
        """POST /api/activity: the model calls of one turn (1-100). Idempotent on each call's `id`, so a retry stores
        nothing twice (BL-006)."""
        await self._request(
            "POST", "/api/activity", json={"session_id": session_id, "message_id": message_id, "calls": calls}
        )

    async def resolve_entities(self, kind: EntityKind, names: list[str]) -> list[Resolution]:
        """GET /api/entities/resolve: fuzzy name matches (top 5 per name) for 1-10 names of one kind."""
        params = [("kind", kind), *(("q", name) for name in names)]
        response = await self._request("GET", "/api/entities/resolve", params=params)
        return [Resolution.model_validate(item) for item in response.json().get("items", [])]

    async def get_clauses(
        self,
        supplier_id: str | None = None,
        topics: list[str] | None = None,
        q: str | None = None,
        top_k: int | None = None,
        min_score: float | None = None,
    ) -> ClauseResult:
        """GET /api/contracts/clauses: the supplier's standard-terms clauses by topic tag, or by semantic search on `q`.
        `min_score` is left to the backend's default (0.70, measured) unless given."""
        params: list[tuple[str, str]] = [("topics", t) for t in topics or []]
        for key, value in (("q", q), ("supplier_id", supplier_id), ("top_k", top_k), ("min_score", min_score)):
            if value is not None:
                params.append((key, str(value)))
        response = await self._request("GET", "/api/contracts/clauses", params=params)
        try:
            return ClauseResult.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise BackendError("invalid_response", "The clause service returned an unexpected answer.") from exc

    async def create_notice(self, payload: dict[str, Any]) -> dict[str, Any]:
        """POST /api/notices: stores a DRAFT notice (nothing is ever sent). Idempotent on `idempotency_key`: the same
        key returns the existing draft. 422 `supplier_not_on_confirmed_path` / `unknown_clause` raise BackendError."""
        response = await self._request("POST", "/api/notices", json=payload)
        try:
            data = response.json()
        except ValueError as exc:
            raise BackendError("invalid_response", "The notice service returned an unexpected answer.") from exc
        if not isinstance(data, dict) or "body" not in data:
            raise BackendError("invalid_response", "The notice service returned an unexpected answer.")
        return data


def _error_body(response: httpx.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except ValueError:
        return {}
    return data.get("error", {}) if isinstance(data, dict) and isinstance(data.get("error"), dict) else {}


def _error_code(response: httpx.Response) -> str:
    return str(_error_body(response).get("code") or ("not_found" if response.status_code == 404 else "backend_error"))


def _error_details(response: httpx.Response) -> dict[str, Any]:
    """Extra fields next to `code`/`message`, inside `error` or beside it (e.g. `candidates`)."""
    try:
        data = response.json()
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    details = {k: v for k, v in data.items() if k != "error"}
    details.update({k: v for k, v in _error_body(response).items() if k not in {"code", "message", "retryable"}})
    if isinstance(details.get("details"), dict):  # a nested `details` object is flattened too
        details.update(details.pop("details"))
    return details


def _error_message(response: httpx.Response) -> str:
    return str(_error_body(response).get("message") or f"Backend returned HTTP {response.status_code}")


_client: BackendClient | None = None


def get_backend_client() -> BackendClient:
    global _client
    if _client is None:
        s = get_settings()
        _client = BackendClient(s.BACKEND_BASE_URL, timeout_s=s.BACKEND_TIMEOUT_S, password=s.APP_PASSWORD)
    return _client


async def close_backend_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
