"""doc_extract_links (BL-003): routing, validation, escalation, clarification, timeouts. Model responses are faked;
the backend is mocked with respx."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
import respx

from app.agents.blast_radius import doc_extract, tools
from app.agents.blast_radius.prompts import TRIAGE_PROMPT
from app.clients import backend
from app.core.config import Settings

BASE = "http://backend.test"
DOC = "doc-1"
SETTINGS = Settings(
    AGENT_MODEL="flash", LIGHT_MODEL="lite", STRONG_MODEL="pro", DOC_MODEL_TIMEOUT_S=0.2, DOC_EXTRACT_BUDGET_S=5.0
)
COMPANIES = {"Brightline Stamping": "c-bright", "Corvan Castings": "c-corvan"}
PARTS = {"AL-HOOD-T1": "p-hood", "AL-XMBR-T1": "p-xmbr"}


def link(src="NorthRiver Aluminum", dst="Brightline Stamping", part="AL-HOOD-T1", quote=None, confidence=0.9):
    quote = quote or f"{src} supplies aluminum sheet 5182-O to {dst} for part {part}"
    return {"from_company": src, "to_company": dst, "material": "aluminum sheet 5182-O", "part": part,
            "quote": quote, "box": [100, 50, 140, 900], "confidence": confidence}  # fmt: skip


class FakeGenai:
    """Fake google.genai client: `routes[page]` is the triage route, `extract[(page, model)]` the links (or an
    exception, or "hang"). Records every call as (purpose, model, page)."""

    def __init__(self, routes, extract):
        self.routes, self.extract, self.calls = routes, extract, []
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=self._generate))

    async def _generate(self, model, contents, config):
        page = int(contents[0].inline_data.data.decode())
        purpose = "triage" if contents[1] == TRIAGE_PROMPT else "extract"
        self.calls.append((purpose, model, page))
        if purpose == "triage":
            body = {"route": self.routes[page], "reason": f"looks {self.routes[page]}"}
        else:
            out = self.extract[(page, model)]
            if out == "hang":
                await asyncio.sleep(30)
            if isinstance(out, Exception):
                raise out
            body = {"links": out}
        usage = SimpleNamespace(prompt_token_count=1000, candidates_token_count=100, thoughts_token_count=0)
        return SimpleNamespace(parsed=None, text=json.dumps(body), usage_metadata=usage)


@pytest.fixture(autouse=True)
async def fresh_client(monkeypatch):
    monkeypatch.setattr(backend, "BACKOFF_S", 0.0)
    monkeypatch.setattr(backend, "_client", backend.BackendClient(BASE, timeout_s=2.0))
    yield
    await backend.close_backend_client()


@pytest.fixture
def api():
    def resolve(request):
        kind = request.url.params["kind"]
        known = COMPANIES if kind == "company" else PARTS
        items = []
        for q in request.url.params.get_list("q"):
            if q in known:
                matches = [{"id": known[q], "name": q, "score": 1.0}]
            elif "?" in q:  # a smudged part: several close parts
                matches = [{"id": i, "name": n, "score": 0.5} for n, i in known.items()]
            else:
                matches = []
            items.append({"q": q, "matches": matches})
        return httpx.Response(200, json={"items": items})

    def proposals(request):
        items = json.loads(request.content)["items"]
        return httpx.Response(200, json={"items": [{"id": f"pr-{i}", **it} for i, it in enumerate(items)]})

    with respx.mock(base_url=BASE, assert_all_called=False) as router:
        router.get("/api/entities/resolve").mock(side_effect=resolve)
        router.post(f"/api/documents/{DOC}/proposals", name="proposals").mock(side_effect=proposals)
        for n in (1, 2, 3):
            router.get(f"/api/documents/{DOC}/pages/{n}").mock(
                return_value=httpx.Response(200, content=str(n).encode())
            )
        yield router


def document(api, pages):
    meta = {"id": DOC, "filename": "decl.pdf", "mime": "application/pdf", "page_count": pages, "created_at": "x"}
    api.get(f"/api/documents/{DOC}").mock(return_value=httpx.Response(200, json=meta))


async def run(fake):
    return await doc_extract.DocumentExtractor(fake, backend.get_backend_client(), SETTINGS).run(DOC)


async def test_typed_page_goes_to_flash_and_handwritten_to_pro(api):
    document(api, 2)
    fake = FakeGenai(
        {1: "typed", 2: "handwritten"},
        {(1, "flash"): [link()], (2, "pro"): [link("Pellworth Silicon", "Corvan Castings", "AL-XMBR-T1")]},
    )
    result = await run(fake)

    assert [(p["n"], p["route"], p["model"], p["escalated"]) for p in result["pages"]] == [
        (1, "typed", "flash", False),
        (2, "handwritten", "pro", False),
    ]
    assert ("triage", "lite", 1) in fake.calls and ("triage", "lite", 2) in fake.calls
    assert all(p["est_cost_usd"] > 0 for p in result["pages"])
    items = result["items"]
    assert [i["extracted_by_model"] for i in items] == ["flash", "pro"]
    # a company new to the map stays proposed with a null id and its raw name; a known one gets its id
    assert (
        items[0]["status"] == "proposed" and items[0]["src_id"] is None and items[0]["src_raw"] == "NorthRiver Aluminum"
    )
    assert items[0]["dst_id"] == "c-bright" and items[0]["part_id"] == "p-hood" and items[0]["id"] == "pr-0"
    assert result["unreadable_pages"] == [] and result["dropped"] == {"invented_company": 0, "invalid": 0}


async def test_a_company_not_in_the_quote_is_dropped_counted_and_escalated_exactly_once(api):
    document(api, 1)
    invented = link(
        src="Acme Metals", quote="NorthRiver Aluminum supplies aluminum sheet to Brightline Stamping, AL-HOOD-T1"
    )
    fake = FakeGenai({1: "typed"}, {(1, "flash"): [invented, link()], (1, "pro"): [invented, link()]})
    result = await run(fake)

    assert [c for c in fake.calls if c[0] == "extract"] == [("extract", "flash", 1), ("extract", "pro", 1)]
    page = result["pages"][0]
    assert (
        page["escalated"] is True
        and page["model"] == "pro"
        and "escalated: 1 link(s) failed validation" in page["reason"]
    )
    assert [i["src_raw"] for i in result["items"]] == ["NorthRiver Aluminum"]  # never "Acme Metals"
    assert result["dropped"]["invented_company"] == 1


async def test_an_unresolved_part_needs_clarification_with_candidates(api):
    document(api, 1)
    smudged = link(dst="Corvan Castings", part="AL-????-T1")
    fake = FakeGenai({1: "typed"}, {(1, "flash"): [smudged]})
    result = await run(fake)

    (item,) = result["items"]
    assert item["status"] == "needs_clarification" and item["part_id"] is None and item["part_raw"] == "AL-????-T1"
    assert {c["name"] for c in item["candidates"] if c["kind"] == "part"} == {"AL-HOOD-T1", "AL-XMBR-T1"}


async def test_a_blank_page_is_unreadable_with_no_extraction(api):
    document(api, 1)
    fake = FakeGenai({1: "blank"}, {})
    result = await run(fake)

    assert result["unreadable_pages"] == [1] and result["items"] == []
    assert [c[0] for c in fake.calls] == ["triage"]
    assert not api.routes["proposals"].called


async def test_an_extraction_timeout_gives_an_unreadable_page_and_never_hangs(api):
    document(api, 2)
    fake = FakeGenai({1: "handwritten", 2: "typed"}, {(1, "pro"): "hang", (2, "flash"): [link()]})
    result = await asyncio.wait_for(run(fake), timeout=3)

    assert result["unreadable_pages"] == [1]
    assert [c for c in fake.calls if c[:2] == ("extract", "pro")] == [("extract", "pro", 1)] * 2  # one retry
    assert len(result["items"]) == 1 and result["items"][0]["page_no"] == 2


async def test_without_an_attached_document_the_tool_asks_for_one():
    result = await tools.doc_extract_links(tool_context=SimpleNamespace(invocation_id="i", state={}))
    assert result["error"]["code"] == "no_document" and "PNG, JPEG or PDF" in result["hint"]


async def test_a_model_service_failure_says_try_again_not_a_clearer_copy(api):
    document(api, 1)
    denied = RuntimeError("403 PERMISSION_DENIED")
    fake = FakeGenai({1: "typed"}, {(1, "flash"): denied, (1, "pro"): denied})
    fake.routes = None  # triage fails too

    result = await run(fake)

    assert result["unreadable_pages"] == [1] and result["items"] == []
    assert "try again" in result["pages"][0]["reason"]


# --- several documents in one message (BL-011) ------------------------------------------------------------------


async def test_several_documents_are_read_in_parallel_up_to_the_limit_and_one_failure_does_not_stop_the_rest(
    monkeypatch,
):
    monkeypatch.setattr(tools, "_doc_slots", __import__("weakref").WeakKeyDictionary())
    monkeypatch.setenv("DOC_CONCURRENCY", "2")
    from app.core.config import get_settings

    get_settings.cache_clear()
    running = peak = 0

    class FakeExtractor:
        def __init__(self, *_):
            pass

        async def run(self, document_id):
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            try:
                await asyncio.sleep(0.05)
                if document_id == "bad":
                    raise tools.BackendError("not_found", "gone", status=404)
                return {"document_id": document_id, "filename": f"{document_id}.pdf", "pages": [], "items": [],
                        "unreadable_pages": [], "dropped": {"invented_company": 0, "invalid": 0}}
            finally:
                running -= 1

    monkeypatch.setattr(tools, "DocumentExtractor", FakeExtractor)
    monkeypatch.setattr(tools, "_genai_client", lambda: None)
    monkeypatch.setattr(tools, "get_backend_client", lambda: None)
    state = {"document_ids": ["a", "bad", "c", "d"]}
    ctx = SimpleNamespace(invocation_id="i", state=state)
    results = await asyncio.gather(*[tools.doc_extract_links(i, tool_context=ctx) for i in ("a", "bad", "c", "d")])

    assert [r.get("document_id") or r["error"]["code"] for r in results] == ["a", "document_not_found", "c", "d"]
    assert peak == 2  # never more than DOC_CONCURRENCY documents at once
    get_settings.cache_clear()
