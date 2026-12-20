"""Line Down tools that call the backend's business APIs: the exposure trace and the production runway.

Each tool has one job, typed and validated inputs and a structured result. Failures come back as
`{"error": {...}, "hint": "..."}` dicts (not exceptions) so the model can act on them.

The exposure verdict (BR1) and the runway and revenue (BR5, BR6) are decided by backend rules (ADR 001), never here
and never by the model: each tool returns the backend result verbatim, and the stream adapter shows it as a card
(`exposure`, `runway`).

No `from __future__ import annotations` here on purpose: ADK builds the function declarations from the real
annotations.
"""

import asyncio
import time
import weakref
from collections.abc import Mapping
from typing import Any

from google.adk.tools import ToolContext

from app.agents.blast_radius.doc_extract import DocumentExtractor
from app.clients.backend import BackendError, get_backend_client
from app.core.config import get_settings
from app.core.genai import make_genai_client
from app.core.logging import log_event

MAX_NAME_CHARS = 200
# A "site" made only of these words names no site ("the fire", "our supplier"): ask, never guess (product C6a).
NOT_A_SITE_NAME = {
    "the", "a", "an", "our", "this", "that", "fire", "flood", "strike", "explosion", "outage", "disruption",
    "incident", "plant", "site", "factory", "mill", "supplier", "vendor", "company", "event",
}  # fmt: skip
UNAVAILABLE_HINT = (
    "Tell the user you can't check {what} right now and give no {result}. Don't guess one. "
    "Retry once first if the error is retryable."
)
# What each tool checks and what it must not invent when it fails, for the error hints.
_WHAT = {
    "graph_trace_exposure": ("the supplier map", "verdict"),
    "erp_runway": ("the ERP data", "runway or revenue figure"),
}


def _error(code: str, message: str, hint: str, retryable: bool = False, **extra: Any) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "retryable": retryable, **extra}, "hint": hint}


def _clean(value: str | None, field: str, tool: str = "graph_trace_exposure") -> tuple[str | None, dict | None]:
    text = (value or "").strip()
    if not text:
        return None, None
    if len(text) > MAX_NAME_CHARS:
        return None, _error(
            "invalid_input",
            f"{field} is {len(text)} characters; the limit is {MAX_NAME_CHARS}.",
            f"Call {tool} again with just the {field} name, e.g. a company name or a vehicle name.",
        )
    return text, None


def _site(value: str | None, tool: str) -> tuple[str | None, dict[str, Any] | None]:
    """A named site, or an error telling the model to ask for it (product C6a: never guess the site)."""
    site, err = _clean(value, "site", tool)
    if err:
        return None, err
    if site is None or set(site.lower().replace("-", " ").split()) <= NOT_A_SITE_NAME:
        return None, _error(
            "site_not_named",
            f"{site!r} is not the name of a site or supplier." if site else "No site was given.",
            "Ask the user which site or supplier is disrupted (its name). Give no answer until they say.",
        )
    return site, None


async def graph_trace_exposure(
    site: str, vehicle: str | None = None, tool_context: ToolContext | None = None
) -> dict[str, Any]:
    """Checks whether a disrupted site reaches our vehicles through confirmed supplier links.

    Use it for every question like "does the fire at <site> affect our <vehicle>?". The verdict is decided by a rule
    over the supplier map: report it as given, never change it.

    Args:
        site: The disrupted site or company, as the user named it, without the event word (a company or plant name).
        vehicle: The vehicle as the user named it (a vehicle name or short form). Leave out to check every vehicle.

    Returns:
        {"site", "vehicle", "verdict": "exposed"|"cannot_rule_out"|"not_exposed", "paths", "unknowns" (the
        shortlist, most urgent first), "unknowns_total" (how many suppliers have no records), "checked_vehicles"},
        or an error with a hint.
    """
    started = time.perf_counter()
    site_name, err = _site(site, "graph_trace_exposure")
    if err:
        log_event(
            "tool_call", tool="graph_trace_exposure", ok=False, code=err["error"]["code"], latency_ms=_ms(started)
        )
        return err
    vehicle_name, err = _clean(vehicle, "vehicle")
    if err:
        return err

    try:
        result = await get_backend_client().trace_exposure(site_name, vehicle_name)
    except BackendError as exc:
        log_event("tool_call", tool="graph_trace_exposure", ok=False, code=exc.code, latency_ms=_ms(started))
        return _backend_error(exc, vehicle_name, "graph_trace_exposure")

    data = result.model_dump(mode="json")
    if tool_context is not None:  # lets a follow-up ("and the other vehicle?") keep the same site (architecture: focus)
        tool_context.state["focus"] = {
            "site_id": (data.get("site") or {}).get("id"),
            "vehicle_id": (data.get("vehicle") or {}).get("id"),
        }
    log_event(
        "tool_call",
        tool="graph_trace_exposure",
        ok=True,
        verdict=data["verdict"],
        paths=len(data.get("paths") or []),
        unknowns=_unknowns_total(data),
        latency_ms=_ms(started),
    )
    return data


async def erp_runway(
    vehicle: str, site: str, line: str | None = None, tool_context: ToolContext | None = None
) -> dict[str, Any]:
    """Production runway: how many production days until the line stops, per affected part, and weekly revenue at risk.

    Use it when the user asks how long they have, when the line stops, or how much money is at risk. It counts only
    parts on a confirmed path from the site, and excludes supplier-held stock. Quote only its numbers.

    Args:
        vehicle: The vehicle as the user named it (a vehicle name).
        site: The disrupted site, as named in this conversation (a company or plant name).
        line: The production line, if the user named one (a plant or line name). Leave out otherwise.

    Returns:
        {"vehicle", "site", "unit": "production_days", "parts": [{"part", "on_hand", "daily_usage",
        "in_transit_counted", "in_transit_excluded", "days" (null when data is missing), "missing"}], "line",
        "revenue_weekly_usd", "revenue_counted_once", "excludes", "note"}, or an error with a hint.
    """
    started = time.perf_counter()
    site_name, err = _site(site, "erp_runway")
    if not err:
        vehicle_name, err = _clean(vehicle, "vehicle", "erp_runway")
        if not err and vehicle_name is None:
            err = _error(
                "vehicle_not_named",
                "No vehicle was given.",
                "Ask the user which vehicle (or line) they mean. Give no runway until they say.",
            )
    if not err:
        line_name, err = _clean(line, "line", "erp_runway")
    if err:
        log_event("tool_call", tool="erp_runway", ok=False, code=err["error"]["code"], latency_ms=_ms(started))
        return err

    try:
        result = await get_backend_client().runway(vehicle_name, site_name, line_name)
    except BackendError as exc:
        log_event("tool_call", tool="erp_runway", ok=False, code=exc.code, latency_ms=_ms(started))
        return _backend_error(exc, vehicle_name, "erp_runway")

    data = _with_days_text(result.model_dump(mode="json"))
    log_event(
        "tool_call",
        tool="erp_runway",
        ok=True,
        vehicle=data.get("vehicle"),
        parts=len(data.get("parts") or []),
        parts_missing_data=sum(1 for p in data.get("parts") or [] if p.get("days") is None),
        line_days=(data.get("line") or {}).get("days"),
        latency_ms=_ms(started),
    )
    return data


def _with_days_text(data: dict[str, Any]) -> dict[str, Any]:
    """Adds `days_text` ("6.0") next to each non-null `days`: numbers can reach the model as "6", and BR5 shows one
    decimal. Nothing else changes; the card gets this same result."""
    for item in [*(data.get("parts") or []), data.get("line") or {}]:
        if isinstance(item, dict) and isinstance(item.get("days"), int | float):
            item["days_text"] = f"{item['days']:.1f}"
    return data


FORMATS = "a PNG, JPEG or PDF of up to 10 MB and 5 pages"
_doc_client: Any = None
_doc_slots: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = weakref.WeakKeyDictionary()


def _doc_slot() -> asyncio.Semaphore:
    """At most DOC_CONCURRENCY documents are read at once, however many the model asks for in one step (BL-011)."""
    loop = asyncio.get_running_loop()
    if loop not in _doc_slots:
        _doc_slots[loop] = asyncio.Semaphore(get_settings().DOC_CONCURRENCY)
    return _doc_slots[loop]


def _genai_client() -> Any:
    """The Gen AI client for the extraction calls (direct, not the agent's model: own timeouts, see doc_extract.py)."""
    global _doc_client
    if _doc_client is None:
        _doc_client = make_genai_client(get_settings())
    return _doc_client


async def doc_extract_links(document_id: str | None = None, tool_context: ToolContext | None = None) -> dict[str, Any]:
    """Reads an attached supplier document (tracing or sourcing declaration) and proposes the supplier links it states.

    Use it when the user attaches a document or asks about one. With several documents attached to one message, call
    it once for each, all in the same step. Every link it returns is only PROPOSED: it is not part
    of the supplier map and must never be used in an exposure or runway answer until a person approves it.

    Args:
        document_id: The document's id. Leave out to use the document attached most recently in this conversation.

    Returns:
        {"document_id", "filename", "pages": [{"n", "route", "model", "reason", "latency_ms", "est_cost_usd",
        "escalated"}], "items": [proposals with "status": "proposed"|"needs_clarification"], "unreadable_pages",
        "dropped": {"invented_company", "invalid"}}, or an error with a hint.
    """
    started = time.perf_counter()
    attached = list((tool_context.state.get("document_ids") if tool_context is not None else None) or [])
    doc_id = (document_id or "").strip() or (attached[-1] if attached else "")
    if not doc_id:
        return _error(
            "no_document",
            "No document is attached to this conversation.",
            f"Ask the user to attach the supplier document ({FORMATS}). Propose nothing until they do.",
        )
    if len(doc_id) > 128:
        return _error("invalid_input", "document_id is too long.", "Call doc_extract_links without a document_id.")

    try:
        async with _doc_slot():
            result = await DocumentExtractor(_genai_client(), get_backend_client(), get_settings()).run(doc_id)
    except BackendError as exc:
        log_event("tool_call", tool="doc_extract_links", ok=False, code=exc.code, latency_ms=_ms(started))
        if exc.status == 404:
            return _error(
                "document_not_found",
                "That document isn't available.",
                f"Ask the user to attach the document again ({FORMATS}). Propose nothing.",
            )
        return _error(
            exc.code,
            exc.message,
            "Tell the user the document couldn't be read right now and nothing was proposed. Retry once if retryable.",
            exc.retryable,
        )
    log_event(
        "tool_call",
        tool="doc_extract_links",
        ok=True,
        proposals=len(result["items"]),
        unreadable=len(result["unreadable_pages"]),
        routes=[p["route"] for p in result["pages"]],
        latency_ms=_ms(started),
    )
    return result


def _backend_error(exc: BackendError, vehicle: str | None, tool: str) -> dict[str, Any]:
    what, result = _WHAT[tool]
    names = [str(c.get("name")) for c in exc.details.get("candidates") or [] if isinstance(c, Mapping)]
    if exc.code == "ambiguous_vehicle":
        listed = ", ".join(names) if names else "the vehicles it could mean"
        return _error(
            "ambiguous_vehicle",
            f"{vehicle!r} matches more than one vehicle.",
            f"Ask the user which vehicle they mean: {listed}. Don't pick one yourself.",
            candidates=names,
        )
    if exc.code == "vehicle_not_found":
        offer = (
            f"Ask the user which vehicle they mean, offering the closest names: {', '.join(names)}."
            if names
            else "Ask the user which vehicle they mean (its model name)."
        )
        return _error(
            "vehicle_not_found",
            f"No vehicle in the map matches {vehicle!r}.",
            f"{offer} Don't pick one yourself, and give no {result} until they answer.",
            candidates=names,
        )
    if exc.status == 422:
        return _error("invalid_input", exc.message, f"Fix the site or vehicle name and call {tool} once.")
    return _error(exc.code, exc.message, UNAVAILABLE_HINT.format(what=what, result=result), exc.retryable)


def _unknowns_total(response: Mapping[str, Any]) -> int:
    """How many suppliers have no records: the total the backend reports, not the length of the shortlist."""
    total = response.get("unknowns_total")
    return total if isinstance(total, int) else len(response.get("unknowns") or [])


def summarize_step(tool_name: str, response: Mapping[str, Any]) -> str | None:
    """StepSummarizer: short result text shown on the finished step."""
    if response.get("error"):
        err = response["error"]
        return str(err.get("message") if isinstance(err, Mapping) else err)[:160]
    if tool_name == "load_skill":
        return f"Loaded {response.get('name', 'skill')}"
    if tool_name == "graph_trace_exposure":
        verdict = response.get("verdict")
        if verdict == "exposed":
            return f"Exposed: {_plural(len(response.get('paths') or []), 'path')}"
        if verdict == "cannot_rule_out":
            return f"Can't rule it out: {_plural(_unknowns_total(response), 'unmapped supplier')}"
        if verdict == "not_exposed":
            return "Not exposed"
    if tool_name == "doc_extract_links":
        items = response.get("items") or []
        unclear = sum(1 for i in items if i.get("status") == "needs_clarification")
        unreadable = len(response.get("unreadable_pages") or [])
        text = f"{_plural(len(items) - unclear, 'link')} proposed"
        if unclear:
            text += f", {unclear} to clarify"
        if unreadable:
            text += f", {_plural(unreadable, 'page')} unreadable"
        return text
    if tool_name == "contract_obligations":
        items, dropped = response.get("items") or [], response.get("dropped_unverified") or 0
        if not response.get("suppliers") and not items:
            text = "No confirmed exposure: no obligations" if not response.get("no_clause") else "No clause covers it"
        else:
            text = f"{_plural(len(items), 'obligation')} quoted"
            if response.get("no_clause"):
                text += f", {_plural(len(response['no_clause']), 'topic')} with no clause"
        return text + (f", {dropped} unverified dropped" if dropped else "")
    if tool_name == "notice_draft":
        return f"Draft for {(response.get('supplier') or {}).get('name', 'supplier')}: needs approval, not sent"
    if tool_name == "erp_runway":
        line = response.get("line") or {}
        if not response.get("parts"):
            return "No confirmed exposure: no runway"
        missing = sum(1 for p in response["parts"] if p.get("days") is None)
        head = f"Line runway {line['days']:.1f} production days" if line.get("days") is not None else "No line runway"
        return head + (f", {_plural(missing, 'part')} without data" if missing else "")
    return None


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'s' if n != 1 else ''}"


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
