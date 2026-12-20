import json

from app.streaming.protocol import (
    PING,
    DoneEvent,
    ErrorEvent,
    SessionEvent,
    Source,
    SourcesEvent,
    Step,
    StepEvent,
    SuggestionEvent,
    TextEvent,
    ThoughtEvent,
    Usage,
    to_sse,
)


def parse(frame: str) -> tuple[str, dict]:
    assert frame.endswith("\n\n")
    event_line, data_line = frame.strip("\n").split("\n")
    assert event_line.startswith("event: ")
    assert data_line.startswith("data: ")
    return event_line[len("event: ") :], json.loads(data_line[len("data: ") :])


def test_session_and_text_frames():
    assert parse(to_sse(SessionEvent(session_id="s1", title="Hi"))) == ("session", {"session_id": "s1", "title": "Hi"})
    assert parse(to_sse(TextEvent(delta="line1\nline2 «ü»"))) == ("text", {"delta": "line1\nline2 «ü»"})


def test_step_is_serialized_flat():
    step = Step(
        id="c1",
        kind="tool",
        name="search_knowledge",
        label="Searching",
        status="running",
        args={"query": "q"},
        started_at=1765400000000,
    )
    name, data = parse(to_sse(StepEvent(step=step)))
    assert name == "step"
    assert data == {
        "id": "c1",
        "kind": "tool",
        "name": "search_knowledge",
        "label": "Searching",
        "status": "running",
        "args": {"query": "q"},
        "summary": None,
        "started_at": 1765400000000,
        "ended_at": None,
    }


def test_other_events():
    assert parse(to_sse(ThoughtEvent(id="t1", stage="search", text="Looking…")))[1] == {
        "id": "t1",
        "stage": "search",
        "text": "Looking…",
    }
    src = Source(n=1, title="How judging works", url=None, snippet="s", slug="judging")
    assert parse(to_sse(SourcesEvent(items=[src])))[1] == {
        "items": [{"n": 1, "title": "How judging works", "url": None, "snippet": "s", "slug": "judging"}]
    }
    assert parse(to_sse(SuggestionEvent(next_prompt="Next?"))) == ("suggestion", {"next_prompt": "Next?"})
    done = DoneEvent(message_id="m", usage=Usage(input_tokens=1, output_tokens=2, llm_calls=3), latency_ms=5, model="g")
    assert parse(to_sse(done)) == (
        "done",
        {
            "message_id": "m",
            "usage": {"input_tokens": 1, "output_tokens": 2, "llm_calls": 3},
            "latency_ms": 5,
            "model": "g",
        },
    )
    assert parse(to_sse(ErrorEvent(code="timeout", message="slow", retryable=True))) == (
        "error",
        {"code": "timeout", "message": "slow", "retryable": True},
    )


def test_ping_is_a_comment():
    assert PING == ": ping\n\n"


def test_usage_add():
    assert Usage(input_tokens=1, output_tokens=2, llm_calls=1).add(Usage(input_tokens=3, llm_calls=1)) == Usage(
        input_tokens=4, output_tokens=2, llm_calls=2
    )
