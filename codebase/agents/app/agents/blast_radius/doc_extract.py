"""Document → proposed supplier links (BL-003; ADR 004 routing, ADR 007 controls). Used by `doc_extract_links`.

Per page, in parallel (at most DOC_PAGE_CONCURRENCY at a time):

1. **Triage** on LIGHT_MODEL with a response schema: `typed | handwritten | low_quality | blank` and a reason.
   A failed triage routes to STRONG_MODEL (the safe default). `blank` → no extraction, page listed as unreadable.
2. **Extract** on AGENT_MODEL (typed) or STRONG_MODEL (handwritten, low_quality) with a response schema limited to
   link fields, so text inside a document can never become an action (C7).
3. **Validate**, deterministically:
   - the schema;
   - `from_company` must appear in the link's quote, `to_company` and the part in the quote or its `context_quote`
     (e.g. a heading such as "Part: <part number>");
     a link naming a company that isn't there is dropped and counted as `invented_company`, a part that isn't there
     as `invalid`;
   - parts resolve with `GET /api/entities/resolve`: one clear match gets its id, anything else becomes
     `needs_clarification` with the candidates (C6, BR4: never a guessed part);
   - companies: one clear match gets its id; no match stays `proposed` with a null id and the raw name kept (a
     company new to the map); several close matches → `needs_clarification`.
4. **Escalate** once to STRONG_MODEL when a non-strong extraction fails validation (schema invalid, a link dropped,
   or confidence < 0.6). A strong extraction is never re-run.

Every model call is logged as `model_call` (purpose, model, route, reason, latency, tokens, estimated cost and the
all-strong baseline cost). Model calls use a direct Gen AI client with their own timeout (DOC_MODEL_TIMEOUT_S) and one
retry, inside a budget for the whole tool (DOC_EXTRACT_BUDGET_S): a page that runs out of time is reported unreadable
with the reason, never left hanging.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from google.genai import types
from pydantic import BaseModel, Field, ValidationError

from app.agents.blast_radius.prompts import DOC_PROMPT_VERSION, EXTRACT_PROMPT, TRIAGE_PROMPT
from app.clients.backend import BackendClient, Resolution
from app.core.config import Settings
from app.core.genai import thinking_config
from app.core.logging import log_event
from app.services.activity import record_call

Route = Literal["typed", "handwritten", "low_quality", "blank"]
MIN_CONFIDENCE = 0.6
CLEAR_MATCH_SCORE = 0.6  # a fuzzy match below this is never trusted as "the" entity
CLEAR_LEAD = 0.2  # the best match wins only this far ahead of the next one (as the backend does for vehicles)
MAX_PROPOSALS = 50  # POST /api/documents/{id}/proposals accepts 1-50


# --- response schemas (what the models may return) -------------------------------------------------------------------


class TriageOut(BaseModel):
    route: Route
    reason: str = Field(max_length=200)


class LinkOut(BaseModel):
    from_company: str = Field(max_length=200)
    to_company: str = Field(max_length=200)
    material: str | None = Field(default=None, max_length=200)
    part: str | None = Field(default=None, max_length=100)
    quote: str = Field(max_length=600)
    context_quote: str | None = Field(default=None, max_length=400)
    box: list[int] | None = None
    confidence: float = Field(ge=0, le=1)


class ExtractOut(BaseModel):
    # No max_length here: Vertex rejects this schema with maxItems (400 INVALID_ARGUMENT, measured 2026-12-18). The
    # 50-proposal cap is applied in code (MAX_PROPOSALS).
    links: list[LinkOut] = Field(default_factory=list)


# --- results ---------------------------------------------------------------------------------------------------------


@dataclass
class PageResult:
    n: int
    route: str = "blank"
    model: str | None = None
    reason: str = ""
    latency_ms: int = 0
    est_cost_usd: float = 0.0
    escalated: bool = False
    readable: bool = True
    items: list[dict[str, Any]] = field(default_factory=list)
    invented_company: int = 0
    invalid: int = 0

    def card(self) -> dict[str, Any]:
        return {
            "n": self.n,
            "route": self.route,
            "model": self.model,
            "reason": self.reason,
            "latency_ms": self.latency_ms,
            "est_cost_usd": round(self.est_cost_usd, 6),
            "escalated": self.escalated,
        }


class _OutOfTime(Exception):
    pass


class _ModelFailed(Exception):
    def __init__(self, last: str, unavailable: bool) -> None:
        super().__init__(last)
        self.unavailable = unavailable  # the service failed (error, timeout), not the page (invalid output)


UNAVAILABLE = "the model service didn't answer, so it wasn't read: try again in a moment"


# --- the pipeline ----------------------------------------------------------------------------------------------------


class DocumentExtractor:
    def __init__(self, client: Any, backend: BackendClient, settings: Settings) -> None:
        self._client = client  # google.genai.Client (or a fake with the same `aio.models.generate_content`)
        self._backend = backend
        self._s = settings
        self._deadline = 0.0

    async def run(self, document_id: str) -> dict[str, Any]:
        started = time.perf_counter()
        self._deadline = time.monotonic() + self._s.DOC_EXTRACT_BUDGET_S
        meta = await self._backend.get_document(document_id)
        pages = list(range(1, meta.page_count + 1))
        semaphore = asyncio.Semaphore(self._s.DOC_PAGE_CONCURRENCY)

        async def one(n: int) -> PageResult:
            async with semaphore:
                return await self._page(document_id, n)

        tasks = {asyncio.create_task(one(n)): n for n in pages}
        # The page tasks enforce the deadline themselves; this outer wait is a backstop so the tool never hangs.
        done, pending = await asyncio.wait(tasks, timeout=self._s.DOC_EXTRACT_BUDGET_S + 5) if tasks else (set(), set())
        for task in pending:
            task.cancel()
        results: list[PageResult] = []
        for task, n in tasks.items():
            if task in done and not task.cancelled() and task.exception() is None:
                results.append(task.result())
            else:
                results.append(_unreadable(n, "ran out of time" if task in pending else "page could not be processed"))
        results.sort(key=lambda r: r.n)

        candidates = [item for r in results for item in r.items][:MAX_PROPOSALS]
        stored = await self._backend.post_proposals(document_id, candidates) if candidates else []
        result = {
            "document_id": document_id,
            "filename": meta.filename,
            "pages": [r.card() for r in results],
            "items": stored,
            "unreadable_pages": [r.n for r in results if not r.readable],
            "dropped": {
                "invented_company": sum(r.invented_company for r in results),
                "invalid": sum(r.invalid for r in results),
            },
        }
        log_event(
            "doc_extract",
            document_id=document_id,
            pages=len(results),
            proposals=len(stored),
            unreadable=len(result["unreadable_pages"]),
            prompt_version=DOC_PROMPT_VERSION,
            latency_ms=_ms(started),
        )
        return result

    # --- one page

    async def _page(self, document_id: str, n: int) -> PageResult:
        page = PageResult(n=n)
        started = time.perf_counter()
        try:
            png = await self._backend.get_page_png(document_id, n)
            image = types.Part.from_bytes(data=png, mime_type="image/png")

            try:
                triage, cost = await self._call(self._s.LIGHT_MODEL, image, TRIAGE_PROMPT, TriageOut, "doc_triage", n)
                page.est_cost_usd += cost
                page.route, page.reason = triage.route, triage.reason
            except _ModelFailed as exc:  # ADR 004: a failed triage goes to the strong model
                page.route, page.reason = "low_quality", f"triage failed ({exc}); sent to the strong model"

            if page.route == "blank":
                page.readable, page.reason = False, page.reason or "blank page"
                page.latency_ms = _ms(started)
                return page

            model = self._s.AGENT_MODEL if page.route == "typed" else self._s.STRONG_MODEL
            items, problem, counts, cost = await self._extract(document_id, n, image, model, page.route, page.reason)
            page.est_cost_usd += cost
            page.model = model
            if problem and model != self._s.STRONG_MODEL:
                page.escalated = True
                page.reason = f"{page.reason}; escalated: {problem}"
                model = self._s.STRONG_MODEL
                items, problem, counts, cost = await self._extract(
                    document_id, n, image, model, page.route, page.reason
                )
                page.est_cost_usd += cost
                page.model = model
            if problem == "schema invalid":
                page.readable, page.reason = False, f"{page.reason}; the page could not be read reliably"
            elif problem == "model unavailable":
                page.readable, page.reason = False, f"{page.reason}; {UNAVAILABLE}"
            page.items = items
            page.invented_company, page.invalid = counts
        except _OutOfTime:
            page = _unreadable(n, "ran out of time", page)
        except Exception as exc:  # one bad page never fails the document
            log_event("doc_page_failed", level=logging.WARNING, page=n, error=type(exc).__name__, detail=str(exc)[:200])
            page = _unreadable(n, "page could not be processed", page)
        page.latency_ms = _ms(started)
        return page

    async def _extract(
        self, document_id: str, n: int, image: types.Part, model: str, route: str, reason: str
    ) -> tuple[list[dict[str, Any]], str | None, tuple[int, int], float]:
        """Returns (items, validation problem or None, (invented_company, invalid), cost)."""
        try:
            out, cost = await self._call(model, image, EXTRACT_PROMPT, ExtractOut, "doc_extract", n, route, reason)
        except _ModelFailed as exc:
            return [], "model unavailable" if exc.unavailable else "schema invalid", (0, 0), 0.0
        items, invented, invalid, low_confidence = await self._validate(out.links, n, model)
        problem = None
        if invented or invalid:
            problem = f"{invented + invalid} link(s) failed validation"
        elif low_confidence:
            problem = f"confidence below {MIN_CONFIDENCE}"
        return items, problem, (invented, invalid), cost

    async def _validate(self, links: Sequence[LinkOut], n: int, model: str) -> tuple[list[dict], int, int, bool]:
        invented = invalid = 0
        kept: list[LinkOut] = []
        for link in links:
            quote, evidence = _norm(link.quote), _norm(f"{link.quote} {link.context_quote or ''}")
            if not _norm(link.from_company) or not _norm(link.to_company):
                invalid += 1
            elif _norm(link.from_company) not in quote or _norm(link.to_company) not in evidence:
                invented += 1  # a company the evidence doesn't show: never proposed (0 invented companies)
            elif link.part and _norm(link.part) not in evidence:
                invalid += 1
            else:
                kept.append(link)
        if not kept:
            return [], invented, invalid, False

        companies = sorted({c for link in kept for c in (link.from_company, link.to_company)})
        parts = sorted({link.part for link in kept if link.part})
        company_res = await self._resolve("company", companies)
        part_res = await self._resolve("part", parts)

        items = []
        for link in kept:
            src_id, src_unclear, src_cands = _pick(link.from_company, company_res.get(link.from_company), "company")
            dst_id, dst_unclear, dst_cands = _pick(link.to_company, company_res.get(link.to_company), "company")
            part_id, part_unclear, part_cands = None, False, []
            if link.part:
                part_id, part_unclear, part_cands = _pick(link.part, part_res.get(link.part), "part")
            unclear = src_unclear or dst_unclear or part_unclear
            candidates = src_cands + dst_cands + part_cands
            items.append(
                {
                    "page_no": n,
                    "kind": "supplies",
                    "src_raw": link.from_company.strip(),
                    "dst_raw": link.to_company.strip(),
                    "part_raw": link.part.strip() if link.part else None,
                    "material": link.material.strip() if link.material else None,
                    "src_id": src_id,
                    "dst_id": dst_id,
                    "part_id": part_id,
                    "status": "needs_clarification" if unclear else "proposed",
                    "candidates": candidates,
                    "evidence_quote": _evidence(link),
                    "evidence_box": _box(link.box),
                    "confidence": round(link.confidence, 3),
                    "extracted_by_model": model,
                }
            )
        low_confidence = any(link.confidence < MIN_CONFIDENCE for link in kept)
        return items, invented, invalid, low_confidence

    async def _resolve(self, kind: str, names: list[str]) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = {}
        for i in range(0, len(names), 10):  # the route takes 1-10 names
            batch = names[i : i + 10]
            resolutions: list[Resolution] = await self._backend.resolve_entities(kind, batch)  # type: ignore[arg-type]
            for name, res in zip(batch, resolutions, strict=False):
                out[name] = [{"id": m.id, "name": m.name, "score": m.score} for m in res.matches]
        return out

    # --- model calls

    async def _call(
        self,
        model: str,
        image: types.Part,
        prompt: str,
        schema: type[BaseModel],
        purpose: str,
        page: int,
        route: str | None = None,
        reason: str | None = None,
    ) -> tuple[Any, float]:
        """One schema-constrained call with its own timeout and one retry, inside the tool's budget."""
        last, unavailable = "no attempt", True
        for attempt in (1, 2):
            remaining = self._deadline - time.monotonic()
            if remaining < 1.0:
                raise _OutOfTime
            started = time.perf_counter()
            try:
                async with asyncio.timeout(min(self._s.DOC_MODEL_TIMEOUT_S, remaining)):
                    response = await self._client.aio.models.generate_content(
                        model=model,
                        contents=[image, prompt],
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            response_schema=schema,
                            temperature=0.0,
                            max_output_tokens=4096 if purpose == "doc_extract" else 256,
                            thinking_config=self._thinking(model),
                        ),
                    )
                parsed = response.parsed if isinstance(response.parsed, schema) else None
                if parsed is None:
                    parsed = schema.model_validate_json(response.text or "")
                cost = self._log_call(purpose, model, page, route, reason, started, response, attempt, ok=True)
                return parsed, cost
            except TimeoutError:
                last, unavailable = "timed out", True
                if self._deadline - time.monotonic() < 1.0:
                    self._log_failed(purpose, model, page, route, started, attempt, last)
                    raise _OutOfTime from None
            except (ValidationError, ValueError) as exc:
                last, unavailable = f"invalid output: {type(exc).__name__}", False
            except Exception as exc:  # network, quota, model errors
                last, unavailable = f"{type(exc).__name__}", True
            self._log_failed(purpose, model, page, route, started, attempt, last)
        raise _ModelFailed(last, unavailable)

    def _thinking(self, model: str) -> types.ThinkingConfig | None:
        # The Pro model rejects MINIMAL (400), so LOW is its floor. Measured 2026-12-18 on the handwritten sample: LOW
        # thinks 0 tokens in some calls and 700-1,100 in others (6 s vs 12-15 s); a thinking_budget of 128 isn't
        # enforced (690 seen). Not capped with max_output_tokens: thinking counts against it, so a cap could cut
        # the JSON off and lose the page. Recall stayed 2/2 either way.
        if model == self._s.STRONG_MODEL:
            return types.ThinkingConfig(thinking_level="LOW", include_thoughts=False)
        return thinking_config(self._s)

    def _log_call(self, purpose, model, page, route, reason, started, response, attempt, ok) -> float:
        um = getattr(response, "usage_metadata", None)
        tokens_in = getattr(um, "prompt_token_count", None) or 0
        thoughts = getattr(um, "thoughts_token_count", None) or 0
        tokens_out = (getattr(um, "candidates_token_count", None) or 0) + thoughts  # thinking is billed as output
        cost = _cost(self._s.model_prices.get(model), tokens_in, tokens_out)
        record_call(
            purpose=purpose,
            model=model,
            route=route or ("light" if purpose == "doc_triage" else "page"),
            reason=reason or ("triage: a light model sorts the page as typed, handwritten or low quality"),
            escalated=bool(reason and "escalated:" in reason),
            latency_ms=_ms(started),
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            settings=self._s,
        )
        log_event(
            "model_call",
            purpose=purpose,
            model=model,
            page=page,
            route=route,
            reason=reason,
            attempt=attempt,
            ok=ok,
            latency_ms=_ms(started),
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            thought_tokens=thoughts,
            est_cost_usd=round(cost, 6),
            baseline_cost_usd=round(_cost(self._s.model_prices.get(self._s.STRONG_MODEL), tokens_in, tokens_out), 6),
        )
        return cost

    def _log_failed(self, purpose, model, page, route, started, attempt, error) -> None:
        log_event(
            "model_call",
            level=logging.WARNING,
            purpose=purpose,
            model=model,
            page=page,
            route=route,
            attempt=attempt,
            ok=False,
            error=error,
            latency_ms=_ms(started),
        )


# --- helpers ---------------------------------------------------------------------------------------------------------

_SPACE = re.compile(r"[\s\u00a0]+")
_DASHES = str.maketrans({"\u2013": "-", "\u2014": "-", "\u2010": "-", "\u2011": "-", "\u2212": "-"})


def _norm(text: str | None) -> str:
    return _SPACE.sub(" ", (text or "").translate(_DASHES)).strip().casefold()


def _pick(name: str, matches: list[dict[str, Any]] | None, kind: str) -> tuple[str | None, bool, list[dict]]:
    """(id, unclear, candidates). One clear match → its id. No match: a company is new to the map (null id, still
    proposed), a part is unclear (BR4: never guessed). Several or only weak matches → unclear, with the candidates."""
    matches = sorted(matches or [], key=lambda m: m["score"], reverse=True)
    exact = [m for m in matches if _norm(m["name"]) == _norm(name)]
    if len(exact) == 1:
        return exact[0]["id"], False, []
    if matches and matches[0]["score"] >= CLEAR_MATCH_SCORE:
        if len(matches) == 1 or matches[0]["score"] - matches[1]["score"] >= CLEAR_LEAD:
            return matches[0]["id"], False, []
    if not matches:
        return None, kind != "company", []
    return None, True, [{"id": m["id"], "name": m["name"], "kind": kind} for m in matches]


def _evidence(link: LinkOut) -> str:
    """The quote, plus the context it needs (e.g. the part heading) when that isn't already in it."""
    quote, context = link.quote.strip(), (link.context_quote or "").strip()
    if context and _norm(context) not in _norm(quote):
        return f"{quote} … {context}"[:1000]
    return quote


def _box(box: list[int] | None) -> list[int] | None:
    if not box or len(box) != 4 or any(not 0 <= v <= 1000 for v in box):
        return None
    ymin, xmin, ymax, xmax = box
    return box if ymin <= ymax and xmin <= xmax else None


def _cost(prices: tuple[float, float] | None, tokens_in: int, tokens_out: int) -> float:
    if not prices:
        return 0.0
    return (tokens_in * prices[0] + tokens_out * prices[1]) / 1_000_000


def _unreadable(n: int, why: str, page: PageResult | None = None) -> PageResult:
    page = page or PageResult(n=n)
    page.readable, page.items = False, []
    page.reason = f"{page.reason}; {why}" if page.reason else why
    return page


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
