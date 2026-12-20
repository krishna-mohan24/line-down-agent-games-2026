"""Blast Radius tools: inputs, error hints the model can act on, and load_skill."""

import json
from types import SimpleNamespace

import httpx
import pytest
import respx

from app.agents.blast_radius import skills, tools
from app.clients import backend

BASE = "http://backend.test"

RESULT = {
    "site": {"query": "NorthRiver", "id": None, "name": None},
    "vehicle": {"id": "v1", "name": "T1 pickup"},
    "verdict": "cannot_rule_out",
    "paths": [],
    "unknowns": [{"id": "c1", "name": "Brightline Stamping", "reason": "no upstream records"}],
    "unknowns_total": 1,
    "checked_vehicles": [{"id": "v1", "name": "T1 pickup", "verdict": "cannot_rule_out"}],
}


@pytest.fixture(autouse=True)
async def fresh_client(monkeypatch):
    monkeypatch.setattr(backend, "BACKOFF_S", 0.0)
    monkeypatch.setattr(backend, "_client", backend.BackendClient(BASE, timeout_s=2.0))
    yield
    await backend.close_backend_client()


@pytest.fixture
def api():
    with respx.mock(base_url=BASE, assert_all_called=False) as router:
        yield router


def ctx():
    return SimpleNamespace(invocation_id="inv-1", state={})


async def test_trace_returns_the_backend_result_verbatim(api):
    route = api.post("/api/graph/exposure").mock(return_value=httpx.Response(200, json=RESULT))
    context = ctx()
    result = await tools.graph_trace_exposure("  NorthRiver ", "pickup", tool_context=context)
    assert result == RESULT
    assert json.loads(route.calls[0].request.content) == {"site": "NorthRiver", "vehicle": "pickup", "max_depth": 6}
    assert context.state["focus"] == {"site_id": None, "vehicle_id": "v1"}


@pytest.mark.parametrize(
    "status, body, code, hint_has",
    [
        (
            422,
            {
                "error": {"code": "ambiguous_vehicle", "message": "Ambiguous", "retryable": False},
                "candidates": [{"id": "a", "name": "T1 pickup"}, {"id": "b", "name": "T2 pickup"}],
            },
            "ambiguous_vehicle",
            "T1 pickup, T2 pickup",
        ),
        (404, {"error": {"code": "vehicle_not_found", "message": "No match"}}, "vehicle_not_found", "which vehicle"),
        (
            404,
            {"error": {"code": "vehicle_not_found", "message": "No match", "candidates": [{"name": "C3 crossover"}]}},
            "vehicle_not_found",
            "offering the closest names: C3 crossover",
        ),
        (503, {"error": {"code": "unavailable", "message": "DB down"}}, "unavailable", "give no verdict"),
    ],
)
async def test_errors_come_back_with_an_actionable_hint(api, status, body, code, hint_has):
    api.post("/api/graph/exposure").mock(return_value=httpx.Response(status, json=body))
    result = await tools.graph_trace_exposure("NorthRiver", "pickup")
    assert result["error"]["code"] == code
    assert hint_has in result["hint"]
    if code == "ambiguous_vehicle":
        assert result["error"]["candidates"] == ["T1 pickup", "T2 pickup"]
    if status == 503:
        assert result["error"]["retryable"] is True


async def test_invalid_inputs_never_reach_the_backend(api):
    route = api.post("/api/graph/exposure").mock(return_value=httpx.Response(200, json=RESULT))
    assert (await tools.graph_trace_exposure("   "))["error"]["code"] == "site_not_named"
    assert (await tools.graph_trace_exposure("x" * 201))["error"]["code"] == "invalid_input"
    assert (await tools.graph_trace_exposure("NorthRiver", "v" * 201))["error"]["code"] == "invalid_input"
    for guess in ("fire", "the fire", "our supplier's plant"):  # no site named: ask, never guess (C6a)
        result = await tools.graph_trace_exposure(guess.replace("'s", ""), "crossover")
        assert result["error"]["code"] == "site_not_named" and "which site" in result["hint"]
    assert not route.called


async def test_load_skill_records_it_and_unknown_names_list_the_skills():
    context = ctx()
    loaded = await skills.load_skill("trace-exposure", tool_context=context)
    assert loaded["name"] == "trace-exposure" and "cannot_rule_out" in loaded["instructions"]
    again = await skills.load_skill("trace-exposure", tool_context=context)
    assert again["already_loaded"] is True and "cannot_rule_out" not in again["instructions"]
    assert context.state["skills_loaded"] == ["trace-exposure"]

    runway = await skills.load_skill("compute-runway", tool_context=context)
    assert runway["name"] == "compute-runway" and "production days" in runway["instructions"]
    assert context.state["skills_loaded"] == ["trace-exposure", "compute-runway"]

    unknown = await skills.load_skill("check-obligations", tool_context=context)
    assert unknown["error"]["code"] == "unknown_skill"
    assert unknown["error"]["available"] == [
        "check-supplier-obligations",
        "compute-runway",
        "read-tracing-document",
        "trace-exposure",
    ]
    assert "trace-exposure" in unknown["hint"]


RUNWAY = {
    "vehicle": "T1 pickup",
    "site": "NorthRiver",
    "unit": "production_days",
    "parts": [
        {
            "part": "Aluminum hood",
            "part_ref": "AL-HOOD-T1",
            "on_hand": 4200,
            "daily_usage": 840,
            "in_transit_counted": [{"qty": 840, "eta_day": 2}],
            "in_transit_excluded": [{"qty": 1680, "eta_day": 9}],
            "days": 6.0,
            "missing": [],
        }
    ],
    "line": {"name": "Dearborn", "days": 6.0, "limiting_part": "Aluminum hood"},
    "revenue_weekly_usd": 210000000,
    "revenue_counted_once": True,
    "excludes": "supplier-held stock",
    "note": None,
}


async def test_runway_returns_the_backend_result_verbatim(api):
    route = api.get("/api/erp/runway").mock(return_value=httpx.Response(200, json=RUNWAY))
    result = await tools.erp_runway(" T1 pickup ", "NorthRiver", "Dearborn")
    assert result["line"].pop("days_text") == "6.0" and result["parts"][0].pop("days_text") == "6.0"
    assert result == RUNWAY  # otherwise the backend result unchanged
    assert dict(route.calls[0].request.url.params) == {"vehicle": "T1 pickup", "site": "NorthRiver", "line": "Dearborn"}
    assert tools.summarize_step("erp_runway", result) == "Line runway 6.0 production days"


@pytest.mark.parametrize(
    "status, body, code, hint_has",
    [
        (
            422,
            {
                "error": {
                    "code": "ambiguous_vehicle",
                    "message": "x",
                    "candidates": [{"name": "T1 pickup"}, {"name": "T2"}],
                }
            },
            "ambiguous_vehicle",
            "T1 pickup, T2",
        ),
        (
            404,
            {"error": {"code": "vehicle_not_found", "message": "x", "candidates": [{"name": "C3 crossover"}]}},
            "vehicle_not_found",
            "offering the closest names: C3 crossover",
        ),
        (503, {"error": {"code": "unavailable", "message": "down"}}, "unavailable", "no runway or revenue figure"),
    ],
)
async def test_runway_errors_come_back_with_an_actionable_hint(api, status, body, code, hint_has):
    api.get("/api/erp/runway").mock(return_value=httpx.Response(status, json=body))
    result = await tools.erp_runway("pickup", "NorthRiver")
    assert result["error"]["code"] == code and hint_has in result["hint"]


async def test_runway_asks_for_an_unnamed_site_or_vehicle(api):
    route = api.get("/api/erp/runway").mock(return_value=httpx.Response(200, json=RUNWAY))
    assert (await tools.erp_runway("T1 pickup", "the fire"))["error"]["code"] == "site_not_named"
    assert (await tools.erp_runway("  ", "NorthRiver"))["error"]["code"] == "vehicle_not_named"
    assert (await tools.erp_runway("T1 pickup", "NorthRiver", "x" * 201))["error"]["code"] == "invalid_input"
    assert not route.called


def test_summary_counts_the_total_not_the_shortlist():
    shortlist = [{"id": f"c{i}", "name": f"Supplier {i}"} for i in range(5)]
    big = {"verdict": "cannot_rule_out", "unknowns": shortlist, "unknowns_total": 40}
    assert tools.summarize_step("graph_trace_exposure", big) == "Can't rule it out: 40 unmapped suppliers"
    old_backend = {"verdict": "cannot_rule_out", "unknowns": shortlist}  # no total reported: fall back to the list
    assert tools.summarize_step("graph_trace_exposure", old_backend) == "Can't rule it out: 5 unmapped suppliers"
