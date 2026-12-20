"""Supplier obligations and draft notices (BL-004; ADR 004 routing, ADR 006 clause check, ADR 007 controls).

`contract_obligations(site, vehicle, question)`:

1. Exposure first (the backend's rule, never the model): the suppliers are the companies on a confirmed path from the
   site. None → "no confirmed exposure", no obligations, nothing invented.
2. Per supplier, its clauses from `GET /api/contracts/clauses` by topic tags (`notification`, `recovery`,
   `force_majeure`, `cover`). With a `question` (a specific right, e.g. "terminate for convenience") the lookup is
   `q=` semantic search instead; an empty answer means **no clause covers it**: a `no_clause` entry and NO model call.
3. STRONG_MODEL (decision-critical) with a response schema `{supplier_id, obligation, clause_no, quote}`.
4. Every claim is checked in code: the supplier and clause number must exist in what the backend returned, and the
   quote must be a whitespace-normalized verbatim substring of that clause's body (C4). A claim that fails is dropped
   and counted in `dropped_unverified`. Only verified claims reach the card (`verified: true`).

`notice_draft(site, supplier, clause_nos)`: resolves the supplier, drafts the body on AGENT_MODEL from the stored
clause text, and stores it as a DRAFT through `POST /api/notices` (idempotent on session + supplier + clause set; the
backend re-checks that the supplier is on a confirmed path, F7). Nothing in this service sends anything (C1): there is
no send tool and no mail code.

Every model call is logged as `model_call` (purpose, route, reason, latency, tokens, estimated cost, baseline cost).

No `from __future__ import annotations` here on purpose: ADK builds the function declarations from the real
annotations.
"""

import asyncio
import hashlib
import json
import logging
import re
import time
from collections import OrderedDict
from typing import Any

from google.adk.tools import ToolContext
from google.genai import types
from pydantic import BaseModel, Field, ValidationError

from app.agents.blast_radius import tools as _tools
from app.agents.blast_radius.doc_extract import _cost, _pick
from app.agents.blast_radius.prompts import (
    NOTICE_PROMPT,
    NOTICE_PROMPT_VERSION,
    OBLIGATIONS_FOCUS,
    OBLIGATIONS_PROMPT,
    OBLIGATIONS_PROMPT_VERSION,
)
from app.agents.blast_radius.tools import _clean, _error, _ms, _site
from app.clients.backend import BackendError, ClauseResult, get_backend_client
from app.core.config import get_settings
from app.core.genai import thinking_config
from app.core.logging import log_event
from app.services.activity import record_call

OBLIGATION_TOPICS = ["notification", "recovery", "force_majeure", "cover"]
ALL_TOPICS = [*OBLIGATION_TOPICS, "payment", "warranty", "confidentiality", "termination"]
MAX_QUESTION_CHARS = 300
MIN_QUOTE_CHARS = 10  # a one-word "quote" proves nothing
MAX_CLAUSES_PER_NOTICE = 10
NO_CLAUSE_NOTE = "No clause in our standard terms covers this."
NOTICE_FOOTER = "This is a draft pending approval. It has not been sent."
NOTICE_MAX_CHARS = 4000
# Added to the notice_draft result for the model (the card drops it): the one wording for "what happens next".
NOTICE_NOTE = (
    'Next step, say it in these words: "Review the draft and approve it in the card. Line Down never sends it; '
    'anything that goes out is done by you, outside Line Down." Also say nothing was sent. Never describe approval '
    "as a step toward sending, and never offer to send."
)
_SPACE = re.compile(r"\s+")

_UNAVAILABLE = (
    "Tell the user you can't check the supplier terms right now, so you can't list any obligation or quote a "
    "clause. Don't guess one. Retry once first if the error is retryable."
)


# --- schemas the model may return -------------------------------------------------------------------------------------


class ObligationOut(BaseModel):
    supplier_id: str = Field(max_length=64)
    obligation: str = Field(max_length=400)
    clause_no: str = Field(max_length=20)
    quote: str = Field(max_length=700)


class ObligationsOut(BaseModel):
    # No max_length on the list: Vertex rejects maxItems in a response schema (see doc_extract.py).
    items: list[ObligationOut] = Field(default_factory=list)


class _ModelFailed(Exception):
    pass


# --- contract_obligations ---------------------------------------------------------------------------------------------


async def contract_obligations(
    site: str | None = None,
    vehicle: str | None = None,
    question: str | None = None,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """What the suppliers on a confirmed path from a disrupted site owe us under our standard purchase terms, each with
    the clause number and the exact quote, checked against the stored terms.

    Use it for "what do our suppliers owe us?", "which clauses apply?" and for a question about a right or term
    (pass it as `question`, e.g. "can we terminate for convenience"). Quote a clause only from this result.
    If `no_clause` lists a topic or your question, no clause covers it: say so and invent nothing. Never claim a
    right that is not in `items`.

    Args:
        site: The disrupted site, as named in this conversation.
        vehicle: The vehicle, if the user named one. Leave out to check every vehicle.
        question: The right or term the user asks about, in their words. Leave out for the general obligations.

    Returns:
        {"site", "vehicle", "contract": {"title", "version"}, "suppliers": [{"id", "name"}], "items": [{"supplier":
        {"id", "name"}, "obligation", "clause_no", "heading", "quote", "verified": true}], "no_clause": [{"topic",
        "note"}], "dropped_unverified"}, or an error with a hint.
    """
    started = time.perf_counter()
    asked, err = _clean(question, "question", "contract_obligations")
    if not err and asked and len(asked) > MAX_QUESTION_CHARS:
        err = _error(
            "invalid_input",
            "The question is too long.",
            "Call contract_obligations again with a short question, e.g. 'terminate for convenience'.",
        )
    site_name: str | None = None
    if not err:
        if (site or "").strip() or not asked:
            site_name, err = _site(site, "contract_obligations")
    vehicle_name: str | None = None
    if not err:
        vehicle_name, err = _clean(vehicle, "vehicle", "contract_obligations")
    if err:
        log_event(
            "tool_call", tool="contract_obligations", ok=False, code=err["error"]["code"], latency_ms=_ms(started)
        )
        return err

    backend = get_backend_client()
    suppliers: list[dict[str, str]] = []
    try:
        if site_name:
            exposure = await backend.trace_exposure(site_name, vehicle_name)
            suppliers = _suppliers_on_paths(exposure.model_dump(mode="json"))
            vehicle_ref = exposure.vehicle
        else:
            vehicle_ref = None
        result = await _obligations(backend, site_name, vehicle_ref, suppliers, asked)
    except BackendError as exc:
        log_event("tool_call", tool="contract_obligations", ok=False, code=exc.code, latency_ms=_ms(started))
        if exc.code in {"ambiguous_vehicle", "vehicle_not_found"} or (exc.status == 422 and site_name):
            return _tools._backend_error(exc, vehicle_name, "graph_trace_exposure")
        return _error(exc.code, exc.message, _UNAVAILABLE, exc.retryable)
    except _ModelFailed as exc:
        log_event("tool_call", tool="contract_obligations", ok=False, code="model_unavailable", latency_ms=_ms(started))
        return _error("model_unavailable", f"The clause check failed: {exc}", _UNAVAILABLE, retryable=True)

    cache_hits = result.pop("cache_hits", 0)  # a log field, not part of the card
    log_event(
        "tool_call",
        tool="contract_obligations",
        ok=True,
        suppliers=len(result["suppliers"]),
        items=len(result["items"]),
        no_clause=len(result["no_clause"]),
        dropped_unverified=result["dropped_unverified"],
        cache_hits=cache_hits,
        latency_ms=_ms(started),
    )
    return result


def _suppliers_on_paths(exposure: dict[str, Any]) -> list[dict[str, str]]:
    """Companies on a confirmed path, after the site itself, in path order, once each."""
    seen: dict[str, dict[str, str]] = {}
    for path in exposure.get("paths") or []:
        for node in (path.get("nodes") or [])[1:]:
            if node.get("kind") == "company" and node.get("id") and node["id"] not in seen:
                seen[node["id"]] = {"id": str(node["id"]), "name": str(node.get("name") or "")}
    return list(seen.values())


async def _obligations(
    backend: Any,
    site: str | None,
    vehicle: dict[str, Any] | None,
    suppliers: list[dict[str, str]],
    question: str | None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "site": site,
        "vehicle": (vehicle or {}).get("name"),
        "contract": None,
        "suppliers": suppliers,
        "items": [],
        "no_clause": [],
        "dropped_unverified": 0,
    }
    if question:
        return await _answer_question(backend, result, suppliers, question)
    if not suppliers:
        result["note"] = (
            "no confirmed exposure: no supplier is on a confirmed path, so there are no obligations to list"
        )
        return result

    looked_up = await asyncio.gather(
        *(backend.get_clauses(supplier_id=s["id"], topics=OBLIGATION_TOPICS) for s in suppliers)
    )
    clauses = {s["id"]: r.items for s, r in zip(suppliers, looked_up, strict=True)}
    result["contract"] = _contract(looked_up)
    found = {t for items in clauses.values() for c in items for t in c.get("topics") or []}
    result["no_clause"] = [{"topic": t, "note": NO_CLAUSE_NOTE} for t in OBLIGATION_TOPICS if t not in found]
    if any(clauses.values()):
        await _verify_into(result, suppliers, clauses, None)
    return result


async def _answer_question(
    backend: Any, result: dict[str, Any], suppliers: list[dict[str, str]], question: str
) -> dict[str, Any]:
    """A specific right: semantic lookup (backend min_score). Nothing found → no_clause and no model call (g13)."""
    hits = await backend.get_clauses(supplier_id=suppliers[0]["id"] if suppliers else None, q=question, top_k=3)
    result["contract"] = _contract([hits])
    if not hits.items:
        result["no_clause"] = [{"topic": question, "note": NO_CLAUSE_NOTE}]
        return result
    if not suppliers:
        result["note"] = (
            "no confirmed exposure: no supplier is on a confirmed path, so there are no obligations to list"
        )
        return result
    clauses = {s["id"]: hits.items for s in suppliers}
    await _verify_into(result, suppliers, clauses, question)
    if not result["items"]:  # the closest clauses don't state it: still no clause covers it
        result["no_clause"] = [{"topic": question, "note": NO_CLAUSE_NOTE}]
    return result


def _contract(results: list[ClauseResult]) -> dict[str, Any] | None:
    for r in results:
        if r.contract:
            return {"title": r.contract.get("title"), "version": r.contract.get("version")}
    return None


# Verified clause matches by content: key = hash of (model, prompt version, question, every clause's number, heading and
# body). A changed clause body is a different key, so a stale match is never served (BL-004 Q11). Process-local and
# bounded; only claims that passed the verbatim check are stored, and they are checked again on every hit.
_CACHE: OrderedDict[str, list[tuple[str, str, str]]] = OrderedDict()
CACHE_MAX = 64


def _cache_key(model: str, question: str | None, clauses: list[dict[str, Any]]) -> str:
    payload = [
        OBLIGATIONS_PROMPT_VERSION,
        model,
        question or "",
        [[c["clause_no"], c.get("heading"), c.get("body")] for c in clauses],
    ]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def _checked(claims: list[tuple[str, str, str]], clauses: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    """(clause_no, obligation, quote) of the claims whose clause exists and whose quote is verbatim (C4), once each."""
    out: list[tuple[str, str, str]] = []
    for clause_no, obligation, quote in claims:
        clause = next((c for c in clauses if c["clause_no"] == clause_no.strip()), None)
        if clause is None or not verbatim(quote, clause.get("body")):
            continue
        entry = (clause["clause_no"], obligation.strip(), _SPACE.sub(" ", quote).strip())
        if entry[0::2] not in [e[0::2] for e in out]:
            out.append(entry)
    return out


async def _verify_into(
    result: dict[str, Any],
    suppliers: list[dict[str, str]],
    clauses: dict[str, list[dict[str, Any]]],
    question: str | None,
) -> None:
    # Suppliers whose clauses are identical (one standard contract) are asked once, through the first of them; the
    # verified items are copied to the others. A group whose clause set was matched before comes from the cache.
    groups: dict[tuple, list[dict[str, str]]] = {}
    for s in suppliers:
        groups.setdefault(tuple((c["clause_no"], c.get("body")) for c in clauses.get(s["id"], [])), []).append(s)
    model = clause_model()
    entries: dict[str, list[tuple[str, str, str]]] = {}  # by the group's first supplier
    misses: list[dict[str, str]] = []
    for g in groups.values():
        rep = g[0]
        cached = _CACHE.get(_cache_key(model, question, clauses.get(rep["id"], [])))
        if cached is not None:
            _CACHE.move_to_end(_cache_key(model, question, clauses.get(rep["id"], [])))
            entries[rep["id"]] = _checked(cached, clauses.get(rep["id"], []))
        else:
            misses.append(rep)
    result["cache_hits"] = len(groups) - len(misses)
    dropped = 0
    if misses:
        claims = await _ask_model(misses, clauses, question)
        by_rep: dict[str, list[tuple[str, str, str]]] = {m["id"]: [] for m in misses}
        for claim in claims:
            if claim.supplier_id.strip() in by_rep:
                by_rep[claim.supplier_id.strip()].append((claim.clause_no, claim.obligation, claim.quote))
        for rep in misses:
            checked = _checked(by_rep[rep["id"]], clauses.get(rep["id"], []))
            entries[rep["id"]] = checked
            if checked:
                _CACHE[_cache_key(model, question, clauses.get(rep["id"], []))] = checked
                while len(_CACHE) > CACHE_MAX:
                    _CACHE.popitem(last=False)
        dropped = len(claims) - sum(len(v) for v in (entries[m["id"]] for m in misses))
    by_no = {
        rep["id"]: {c["clause_no"]: c for c in clauses.get(rep["id"], [])} for rep in (g[0] for g in groups.values())
    }
    items: list[dict[str, Any]] = []
    for g in groups.values():
        for clause_no, obligation, quote in entries[g[0]["id"]]:
            for member in g:
                items.append(
                    {
                        "supplier": {"id": member["id"], "name": member["name"]},
                        "obligation": obligation,
                        "clause_no": clause_no,
                        "heading": by_no[g[0]["id"]][clause_no].get("heading"),
                        "quote": quote,
                        "verified": True,
                    }
                )
    order = {s["id"]: i for i, s in enumerate(suppliers)}
    items.sort(key=lambda i: (order[i["supplier"]["id"]], _clause_key(i["clause_no"])))
    result["items"] = items
    result["dropped_unverified"] = max(dropped, 0)


def clause_model() -> str:
    """The clause-matching model: STRONG_MODEL (ADR 004) unless CLAUSE_MODEL overrides it."""
    s = get_settings()
    return s.CLAUSE_MODEL.strip() or s.STRONG_MODEL


def verbatim(quote: str | None, body: str | None) -> bool:
    """C4: the quote is a whitespace-normalized verbatim substring of the clause body (and says something)."""
    q = _SPACE.sub(" ", quote or "").strip()
    return len(q) >= MIN_QUOTE_CHARS and q in _SPACE.sub(" ", body or "")


def _clause_key(clause_no: str) -> tuple[int, ...]:
    return tuple(int(p) if p.isdigit() else 0 for p in clause_no.split("."))


# --- the model call ---------------------------------------------------------------------------------------------------


def _supplier_block(suppliers: list[dict[str, str]], clauses: dict[str, list[dict[str, Any]]]) -> str:
    blocks = []
    for s in suppliers:
        lines = [f"Supplier: {s['name']} (supplier_id: {s['id']})"]
        for c in clauses.get(s["id"], []):
            lines.append(f"Clause {c['clause_no']} {c.get('heading') or ''}\n{c.get('body') or ''}")
        blocks.append("\n\n".join(lines))
    return "\n\n---\n\n".join(blocks)


async def _ask_model(
    suppliers: list[dict[str, str]], clauses: dict[str, list[dict[str, Any]]], question: str | None
) -> list[ObligationOut]:
    prompt = OBLIGATIONS_PROMPT.format(
        focus=OBLIGATIONS_FOCUS.format(question=question) if question else "",
        suppliers=_supplier_block(suppliers, clauses),
    )
    s = get_settings()
    model = clause_model()
    reason = "specific right asked: decision-critical clause match" if question else "decision-critical clause match"
    out = await _generate(
        model,
        prompt,
        ObligationsOut,
        purpose="clauses",
        route="strong" if model == s.STRONG_MODEL else "configured",
        reason=reason,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ObligationsOut,
            temperature=0.0,
            max_output_tokens=4096,
            # The Pro model rejects MINIMAL, so LOW is its floor (see doc_extract._thinking).
            thinking_config=(
                types.ThinkingConfig(thinking_level="LOW", include_thoughts=False)
                if model == s.STRONG_MODEL
                else thinking_config(s)
            ),
        ),
    )
    return out.items


async def _generate(
    model: str, prompt: str, schema: type[BaseModel] | None, *, purpose: str, route: str, reason: str,
    config: types.GenerateContentConfig,
) -> Any:  # fmt: skip
    """One model call with its own timeout and one retry; logged as `model_call`. Returns the parsed schema object, or
    the response text when `schema` is None."""
    s = get_settings()
    deadline = time.monotonic() + s.DOC_EXTRACT_BUDGET_S
    last = "no attempt"
    for attempt in (1, 2):
        remaining = deadline - time.monotonic()
        if remaining < 1.0:
            raise _ModelFailed("timed out")
        started = time.perf_counter()
        try:
            async with asyncio.timeout(min(s.DOC_MODEL_TIMEOUT_S, remaining)):
                response = await _tools._genai_client().aio.models.generate_content(
                    model=model, contents=[prompt], config=config
                )
            if schema is None:
                text = (response.text or "").strip()
                if not text:
                    raise ValueError("empty output")
                parsed: Any = text
            else:
                parsed = response.parsed if isinstance(response.parsed, schema) else None
                if parsed is None:
                    parsed = schema.model_validate_json(response.text or "")
            _log_call(s, purpose, model, route, reason, started, response, attempt, ok=True)
            return parsed
        except TimeoutError:
            last = "timed out"
        except (ValidationError, ValueError) as exc:
            last = f"invalid output: {type(exc).__name__}"
        except Exception as exc:  # network, quota, model errors
            last = type(exc).__name__
        log_event(
            "model_call",
            level=logging.WARNING,
            purpose=purpose,
            model=model,
            route=route,
            attempt=attempt,
            ok=False,
            error=last,
            latency_ms=_ms(started),
        )
    raise _ModelFailed(last)


def _log_call(
    s: Any, purpose: str, model: str, route: str, reason: str, started: float, response: Any, attempt: int, ok: bool
) -> None:  # noqa: E501
    um = getattr(response, "usage_metadata", None)
    tokens_in = getattr(um, "prompt_token_count", None) or 0
    thoughts = getattr(um, "thoughts_token_count", None) or 0
    tokens_out = (getattr(um, "candidates_token_count", None) or 0) + thoughts  # thinking is billed as output
    record_call(
        purpose=purpose,
        model=model,
        route=route,
        reason=reason,
        latency_ms=_ms(started),
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        settings=s,
    )
    log_event(
        "model_call",
        purpose=purpose,
        model=model,
        route=route,
        reason=reason,
        prompt_version=OBLIGATIONS_PROMPT_VERSION if purpose == "clauses" else NOTICE_PROMPT_VERSION,
        attempt=attempt,
        ok=ok,
        latency_ms=_ms(started),
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        thought_tokens=thoughts,
        est_cost_usd=round(_cost(s.model_prices.get(model), tokens_in, tokens_out), 6),
        baseline_cost_usd=round(_cost(s.model_prices.get(s.STRONG_MODEL), tokens_in, tokens_out), 6),
    )


# --- notice_draft -----------------------------------------------------------------------------------------------------


def idempotency_key(session_id: str, supplier_id: str, clause_nos: list[str]) -> str:
    """`<session_id>:<supplier_id>:<sorted clause_nos joined by comma>` (BL-004 plan §6)."""
    return f"{session_id}:{supplier_id}:{','.join(sorted(clause_nos))}"


async def notice_draft(
    site: str,
    supplier: str,
    clause_nos: list[str],
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Drafts a notice to one supplier citing the given clauses of our standard terms, and stores it as a DRAFT that a
    person must approve. Nothing is sent: this tool cannot send anything.

    Use it only for a supplier on a confirmed path from the site (from contract_obligations), once per supplier. If it
    returns an error, follow its hint and don't try another site.

    Args:
        site: The disrupted site, as named in this conversation.
        supplier: The supplier's name, as in the obligations result.
        clause_nos: The clause numbers to cite, from the obligations result (e.g. ["7.2", "7.3"]), 1 to 10.

    Returns:
        The draft notice {"id", "site", "supplier": {"id", "name"}, "body", "clauses", "status": "draft", "label"}, or
        an error with a hint.
    """
    started = time.perf_counter()
    site_name, err = _site(site, "notice_draft")
    supplier_name: str | None = None
    if not err:
        supplier_name, err = _clean(supplier, "supplier", "notice_draft")
        if not err and not supplier_name:
            err = _error(
                "supplier_not_named",
                "No supplier was given.",
                "Ask the user which supplier the notice is for. Draft nothing until they say.",
            )
    nos = sorted({str(n).strip() for n in clause_nos or [] if str(n).strip()})
    if not err and not 1 <= len(nos) <= MAX_CLAUSES_PER_NOTICE:
        err = _error(
            "invalid_input",
            f"Give 1 to {MAX_CLAUSES_PER_NOTICE} clause numbers.",
            "Call contract_obligations first and cite the clause numbers it returned.",
        )
    if err:
        log_event("tool_call", tool="notice_draft", ok=False, code=err["error"]["code"], latency_ms=_ms(started))
        return err

    backend = get_backend_client()
    try:
        resolved = await _resolve_supplier(backend, supplier_name or "")
        if "error" in resolved:
            log_event(
                "tool_call", tool="notice_draft", ok=False, code=resolved["error"]["code"], latency_ms=_ms(started)
            )
            return resolved
        exposure = await backend.trace_exposure(site_name or "")
        if not any(n.get("id") == resolved["id"] for path in exposure.paths for n in path.get("nodes") or []):
            # F7 before any model call; the backend checks again when the draft is stored.
            log_event(
                "tool_call",
                tool="notice_draft",
                ok=False,
                code="supplier_not_on_confirmed_path",
                latency_ms=_ms(started),
            )
            return _notice_error(
                BackendError("supplier_not_on_confirmed_path", "not on a confirmed path", 422), resolved["name"]
            )
        terms = await backend.get_clauses(supplier_id=resolved["id"], topics=ALL_TOPICS)
        by_no = {c["clause_no"]: c for c in terms.items}
        unknown = [n for n in nos if n not in by_no]
        if unknown:
            log_event("tool_call", tool="notice_draft", ok=False, code="unknown_clause", latency_ms=_ms(started))
            return _error(
                "unknown_clause",
                f"The terms have no clause {', '.join(unknown)}.",
                "Cite only clause numbers returned by contract_obligations. Call notice_draft again once with those.",
                available=sorted(by_no, key=_clause_key),
            )
        body = await _draft_body(resolved["name"], site_name or "", [by_no[n] for n in nos])
        payload = {
            "session_id": _session_id(tool_context),
            "site": site_name,
            "supplier_id": resolved["id"],
            "clause_nos": nos,
            "body": body,
            "idempotency_key": idempotency_key(_session_id(tool_context), resolved["id"], nos),
        }
        notice = await backend.create_notice(payload)
    except BackendError as exc:
        log_event("tool_call", tool="notice_draft", ok=False, code=exc.code, latency_ms=_ms(started))
        return _notice_error(exc, resolved_name=supplier_name)
    except _ModelFailed as exc:
        log_event("tool_call", tool="notice_draft", ok=False, code="model_unavailable", latency_ms=_ms(started))
        return _error(
            "model_unavailable",
            f"The draft could not be written: {exc}",
            "Tell the user the draft couldn't be written right now and nothing was drafted or sent. Retry once.",
            retryable=True,
        )

    notice = {**notice, "assistant_note": NOTICE_NOTE}
    log_event(
        "tool_call",
        tool="notice_draft",
        ok=True,
        clauses=len(nos),
        status=notice.get("status"),
        latency_ms=_ms(started),
    )
    return notice


def _session_id(tool_context: ToolContext | None) -> str:
    session = getattr(tool_context, "session", None)
    return str(getattr(session, "id", None) or "no-session")


async def _resolve_supplier(backend: Any, name: str) -> dict[str, Any]:
    """One clear supplier match → {"id", "name"}; else an error telling the model to ask which supplier."""
    resolutions = await backend.resolve_entities("company", [name])
    matches = [{"id": m.id, "name": m.name, "score": m.score} for r in resolutions for m in r.matches]
    supplier_id, unclear, candidates = _pick(name, matches, "company")
    if supplier_id:
        return {"id": supplier_id, "name": next(m["name"] for m in matches if m["id"] == supplier_id)}
    names = [c["name"] for c in candidates]
    if unclear and names:
        return _error(
            "ambiguous_supplier",
            f"{name!r} matches more than one supplier.",
            f"Ask the user which supplier they mean: {', '.join(names)}. Draft nothing until they say.",
            candidates=names,
        )
    return _error(
        "supplier_not_found",
        f"No supplier in the map matches {name!r}.",
        "Tell the user that supplier isn't in our map, so no notice can be drafted for it. Ask which supplier they "
        "mean, or draft nothing.",
    )


def _notice_error(exc: BackendError, resolved_name: str | None) -> dict[str, Any]:
    name = resolved_name or "that supplier"
    if exc.code == "supplier_not_on_confirmed_path":
        return _error(
            "supplier_not_on_confirmed_path",
            f"{name} is not on a confirmed supply path from this site to a vehicle.",
            f"No notice can be drafted for {name}. Tell the user why: our supplier map has no confirmed link from "
            "the site to this supplier, so a notice would be unfounded. Don't retry, don't try another site or "
            "supplier, and say nothing was drafted or sent.",
        )
    if exc.code == "unknown_clause":
        return _error(
            "unknown_clause",
            exc.message,
            "Cite only clause numbers returned by contract_obligations. Call notice_draft again once with those.",
        )
    return _error(
        exc.code,
        exc.message,
        "Tell the user the draft couldn't be saved right now and nothing was drafted or sent. Retry once if retryable.",
        exc.retryable,
    )


async def _draft_body(supplier: str, site: str, clauses: list[dict[str, Any]]) -> str:
    listed = "\n\n".join(f"Clause {c['clause_no']} {c.get('heading') or ''}\n{c.get('body') or ''}" for c in clauses)
    prompt = NOTICE_PROMPT.format(supplier=supplier, site=site, clauses=listed)
    s = get_settings()
    text = await _generate(
        s.AGENT_MODEL,
        prompt,
        None,
        purpose="notice_draft",
        route="flash",
        reason="short factual draft from verified clause text",
        config=types.GenerateContentConfig(temperature=0.2, max_output_tokens=1024, thinking_config=thinking_config(s)),
    )
    return finish_body(text)


def finish_body(text: str) -> str:
    """The model's text plus the fixed closing line: a person sees that it is a draft pending approval, whatever the
    model wrote. Cut to fit the backend's 4000-character limit."""
    room = NOTICE_MAX_CHARS - len(NOTICE_FOOTER) - 2
    return f"{text.strip()[:room].rstrip()}\n\n{NOTICE_FOOTER}"
