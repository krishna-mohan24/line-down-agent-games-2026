import pytest

from app.agents.blast_radius import SPEC as BLAST_RADIUS
from app.streaming.adk_adapter import AdkStreamAdapter, AgentRunError, cited_numbers
from app.streaming.protocol import CardEvent, StepEvent, TextEvent
from tests.fakes import call_part, event, fixture_script, fixture_sources, fixture_summary, response_part, text_part


def make_adapter(signals=None):
    return AdkStreamAdapter(
        answer_author="writer",
        source_extractor=fixture_sources,
        step_summarizer=fixture_summary,
        tool_labels={"search_knowledge": "Searching the knowledge base"},
        agent_labels={"researcher": "Researching", "writer": "Writing"},
        on_signal=(signals.append if signals is not None else None),
        clock_ms=lambda: 1000,
    )


def run(adapter, events):
    out = []
    for ev in events:
        out.extend(adapter.process(ev))
    out.extend(adapter.finish())
    return out


def test_full_fixture_run():
    signals = []
    adapter = make_adapter(signals)
    out = run(adapter, fixture_script())

    steps = [(e.step.id, e.step.status) for e in out if isinstance(e, StepEvent)]
    assert steps == [
        ("agent-researcher", "running"),
        ("c1", "running"),
        ("c1", "done"),
        ("agent-researcher", "done"),
        ("agent-writer", "running"),
        ("agent-writer", "done"),
    ]
    texts = [e.delta for e in out if isinstance(e, TextEvent)]
    assert texts == ["Agentic UX is scored ", "on trust features [1]."]  # final event not duplicated
    assert adapter.answer_text == "Agentic UX is scored on trust features [1]."

    tool_step = next(e.step for e in out if isinstance(e, StepEvent) and e.step.id == "c1" and e.step.status == "done")
    assert tool_step.label == "Searching the knowledge base"
    assert tool_step.args == {"query": "agentic ux"}
    assert tool_step.summary == "2 passages from 2 articles"

    assert [s.n for s in adapter.sources] == [1, 2]
    assert [s.slug for s in adapter.cited_sources()] == ["agentic-ux"]
    assert (adapter.usage.input_tokens, adapter.usage.output_tokens, adapter.usage.llm_calls) == (600, 70, 3)

    kinds = [(s.kind, s.name) for s in signals]
    assert kinds == [
        ("run_start", None),
        ("agent_start", "researcher"),
        ("tool_start", "search_knowledge"),
        ("tool_end", "search_knowledge"),
        ("agent_end", "researcher"),
        ("agent_start", "writer"),
        ("answer_start", "writer"),
        ("agent_end", "writer"),
    ]


def test_researcher_text_is_never_streamed_and_thoughts_are_skipped():
    adapter = make_adapter()
    out = run(
        adapter,
        [
            event("researcher", text_part("internal notes"), partial=True),
            event("writer", text_part("hidden reasoning", thought=True), partial=True),
            event("writer", text_part("Answer."), partial=True),
        ],
    )
    assert [e.delta for e in out if isinstance(e, TextEvent)] == ["Answer."]


def test_final_only_text_is_emitted_once():
    adapter = make_adapter()
    out = run(adapter, [event("writer", text_part("Whole answer."))])
    assert [e.delta for e in out if isinstance(e, TextEvent)] == ["Whole answer."]


def test_final_with_extra_suffix_emits_only_the_rest():
    adapter = make_adapter()
    out = run(
        adapter,
        [
            event("writer", text_part("Hello "), partial=True),
            event("writer", text_part("Hello world")),
        ],
    )
    assert [e.delta for e in out if isinstance(e, TextEvent)] == ["Hello ", "world"]
    assert adapter.answer_text == "Hello world"


def test_function_calls_in_partial_events_are_ignored_and_deduplicated():
    adapter = make_adapter()
    call = call_part("c9", "search_knowledge", {"query": "x"})
    out = run(
        adapter,
        [
            event("researcher", call, partial=True),
            event("researcher", call),
            event("researcher", call),
        ],
    )
    running = [e for e in out if isinstance(e, StepEvent) and e.step.id == "c9" and e.step.status == "running"]
    assert len(running) == 1


def test_tool_error_marks_step_error_and_unanswered_call_closes_as_error():
    adapter = make_adapter()
    out = run(
        adapter,
        [
            event("researcher", call_part("a", "search_knowledge", {"query": "x"}), call_part("b", "get_article", {})),
            event(
                "researcher",
                response_part("a", "search_knowledge", {"error": {"code": "backend_unavailable", "message": "down"}}),
            ),
        ],
    )
    final = {e.step.id: e.step for e in out if isinstance(e, StepEvent)}
    assert final["a"].status == "error" and final["a"].summary == "down"
    assert final["b"].status == "error"
    assert adapter.sources == []


def test_cited_numbers_accepts_single_adjacent_and_grouped_citations():
    text = "Fact one [1]. Fact two [2][3]. Both [1, 4] and [5,6]. Cues [9]: here. A link [7](https://x).\n[8]: https://example.com"
    assert cited_numbers(text) == {1, 2, 3, 4, 5, 6, 9}


def test_model_error_is_retryable_and_hides_the_raw_message():
    raw = "429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'Resource exhausted...'}}"
    error = event("writer")
    error.content, error.error_code, error.error_message = None, "RESOURCE_EXHAUSTED", raw
    with pytest.raises(AgentRunError) as caught:
        make_adapter().process(error)
    assert caught.value.code == "model_resource_exhausted"
    assert caught.value.retryable
    assert "429" not in caught.value.message


G01_RESULT = {
    "site": {"query": "NorthRiver", "id": None, "name": None},
    "vehicle": {"id": "v1", "name": "T1 pickup"},
    "verdict": "cannot_rule_out",
    "paths": [],
    "unknowns": [
        {"id": "c1", "name": "Brightline Stamping", "reason": "no upstream records"},
        {"id": "c2", "name": "Corvan Castings", "reason": "no upstream records"},
    ],
    "checked_vehicles": [{"id": "v1", "name": "T1 pickup", "verdict": "cannot_rule_out"}],
}


def blast_radius_adapter():
    return AdkStreamAdapter(
        answer_author=BLAST_RADIUS.answer_author,
        card_extractor=BLAST_RADIUS.card_extractor,
        step_summarizer=BLAST_RADIUS.step_summarizer,
        clock_ms=lambda: 1000,
    )


def test_tool_result_becomes_a_card_verbatim_right_after_its_step_done():
    adapter = blast_radius_adapter()
    args = {"site": "NorthRiver", "vehicle": "pickup"}
    out = run(
        adapter,
        [
            event("blast_radius", call_part("t1", "graph_trace_exposure", args)),
            event("blast_radius", response_part("t1", "graph_trace_exposure", G01_RESULT)),
            event("blast_radius", text_part("I can't rule it out.")),
        ],
    )
    names = [type(e).__name__ for e in out]
    done_at = next(i for i, e in enumerate(out) if isinstance(e, StepEvent) and e.step.status == "done")
    assert names[done_at + 1] == "CardEvent"
    card = out[done_at + 1]
    assert (card.id, card.kind) == ("t1", "exposure")
    assert card.data == G01_RESULT  # verbatim: the tool result, never model text
    assert out[done_at].step.summary == "Can't rule it out: 2 unmapped suppliers"
    assert [c.model_dump() for c in adapter.cards] == [{"id": "t1", "kind": "exposure", "data": G01_RESULT}]


def test_no_card_for_a_failed_tool_or_a_tool_without_cards():
    adapter = blast_radius_adapter()
    error = {"error": {"code": "vehicle_not_found", "message": "No vehicle"}, "hint": "Ask which vehicle."}
    out = run(
        adapter,
        [
            event("blast_radius", call_part("s", "load_skill", {"name": "trace-exposure"})),
            event("blast_radius", response_part("s", "load_skill", {"name": "trace-exposure", "instructions": "…"})),
            event("blast_radius", call_part("t", "graph_trace_exposure", {"site": "NorthRiver", "vehicle": "boat"})),
            event("blast_radius", response_part("t", "graph_trace_exposure", error)),
        ],
    )
    assert not [e for e in out if isinstance(e, CardEvent)]


def test_runway_tool_result_becomes_a_runway_card():
    runway = {
        "vehicle": "T1 pickup",
        "unit": "production_days",
        "parts": [{"part": "Hood", "days": None}],
        "line": None,
    }
    adapter = blast_radius_adapter()
    out = run(
        adapter,
        [
            event("blast_radius", call_part("r1", "erp_runway", {"vehicle": "T1 pickup", "site": "NorthRiver"})),
            event("blast_radius", response_part("r1", "erp_runway", runway)),
        ],
    )
    done_at = next(i for i, e in enumerate(out) if isinstance(e, StepEvent) and e.step.status == "done")
    card = out[done_at + 1]
    assert isinstance(card, CardEvent)
    assert (card.id, card.kind, card.data) == ("r1", "runway", runway)


def test_document_tool_result_becomes_a_link_proposals_card():
    proposals = {
        "document_id": "doc-1",
        "filename": "decl.pdf",
        "pages": [{"n": 1, "route": "typed", "model": "gemini-3.5-flash", "reason": "typed table"}],
        "items": [{"id": "pr-0", "status": "proposed", "src_raw": "NorthRiver Aluminum"}],
        "unreadable_pages": [],
        "dropped": {"invented_company": 0, "invalid": 0},
    }
    adapter = blast_radius_adapter()
    out = run(
        adapter,
        [
            event("blast_radius", call_part("d1", "doc_extract_links", {})),
            event("blast_radius", response_part("d1", "doc_extract_links", proposals)),
        ],
    )
    card = next(e for e in out if isinstance(e, CardEvent))
    assert (card.id, card.kind, card.data) == ("d1", "link_proposals", proposals)
