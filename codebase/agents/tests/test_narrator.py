import asyncio

from app.streaming.narrator import (
    NarratorCore,
    PlannedThought,
    TemplateThoughtGenerator,
    ThoughtNarrator,
    clean_plan,
)
from app.streaming.stages import Signal
from tests.fakes import FIXTURE_STAGES as STAGES

LINES = {
    "understand": ["U1", "U2"],
    "search": ["S1", "S2"],
    "read": ["R1"],
    "compose": ["C1"],
}


def core(**kw) -> NarratorCore:
    # Binary-exact times (0.25 steps) keep the fake clock free of float drift.
    c = NarratorCore(stages=STAGES, min_gap_s=0.5, trickle_s=1.5, **kw)
    c.set_lines({k: list(v) for k, v in LINES.items()})
    return c


def drain(c: NarratorCore, until: float, step: float = 0.25, start: float = 0.0):
    """Poll on a fake clock and return (time, stage, text) of every released line."""
    out, t = [], start
    while t <= until + 1e-9:
        th = c.poll(t)
        if th is not None:
            out.append((round(t, 2), th.stage, th.text))
        t += step
    return out


def test_order_gap_and_trickle():
    c = core()
    c.signal(Signal("run_start"), 0.0)
    released = drain(c, until=1.0)
    assert released == [(0.0, "understand", "U1")]  # second line waits for the trickle interval
    c.signal(Signal("tool_start", name="search_knowledge", args={"query": "q"}), 1.0)
    released = drain(c, until=4.0, start=1.0)
    # first line of a new stage right away (gap already satisfied), then the trickle
    assert released == [(1.0, "search", "S1"), (2.5, "search", "S2")]


def test_min_gap_between_stages():
    c = core()
    c.signal(Signal("run_start"), 0.0)
    assert c.poll(0.0).text == "U1"
    c.signal(Signal("tool_start", name="search_knowledge"), 0.1)  # stage changes quickly
    assert c.poll(0.3) is None  # still inside the 500 ms gap
    assert c.poll(0.5).text == "S1"


def test_skipped_stages_drop_pending_lines_and_never_go_back():
    c = core()
    c.signal(Signal("run_start"), 0.0)
    assert c.poll(0.0).text == "U1"
    c.signal(Signal("agent_end", name="researcher"), 0.2)  # jump straight to compose
    assert [t[2] for t in drain(c, until=5.0, start=0.2)] == ["C1"]  # U2, S*, R* never shown
    c.signal(Signal("tool_start", name="search_knowledge"), 5.0)  # earlier stage: ignored
    assert drain(c, until=8.0, start=5.0) == []


def test_nothing_after_first_answer_token():
    c = core()
    c.signal(Signal("run_start"), 0.0)
    assert c.poll(0.0) is not None
    c.signal(Signal("answer_start", name="writer"), 0.1)
    c.signal(Signal("agent_start", name="writer"), 0.2)
    assert drain(c, until=5.0, start=0.1) == []
    assert c.stopped


def test_lines_arriving_late_start_at_current_stage():
    c = NarratorCore(stages=STAGES, min_gap_s=0.5, trickle_s=1.5)
    c.signal(Signal("run_start"), 0.0)
    c.signal(Signal("tool_start", name="search_knowledge", args={"query": "agentic ux"}), 0.5)
    assert c.poll(1.0) is None  # plan not ready yet
    templates = clean_plan(TemplateThoughtGenerator.build(STAGES), STAGES)
    c.set_lines(templates)
    first = c.poll(1.2)
    assert first.stage == "search"
    assert "agentic ux" in first.text  # {query} placeholder filled from the tool args


def test_clean_plan_filters_unknown_stages_caps_lines_and_words():
    plan = [
        PlannedThought(stage="search", text="one"),
        PlannedThought(stage="search", text="two"),
        PlannedThought(stage="search", text="three"),
        PlannedThought(stage="bogus", text="x"),
        PlannedThought(stage="read", text=" ".join(["w"] * 30)),
    ]
    lines = clean_plan(plan, STAGES)
    assert lines["search"] == ["one", "two"]
    assert "bogus" not in lines
    assert lines["read"][0].endswith("…") and len(lines["read"][0].split()) == 16


class SlowGenerator:
    async def generate(self, question, stages):
        await asyncio.sleep(10)
        return []


class FailingGenerator:
    async def generate(self, question, stages):
        raise RuntimeError("quota")


class GoodGenerator:
    async def generate(self, question, stages):
        return [PlannedThought(stage="understand", text="I'm working out what you need.")]


async def _first_thought(generator, timeout_s=0.05):
    narrator = ThoughtNarrator(
        generator, STAGES, question="How is Agentic UX scored?", timeout_s=timeout_s, min_gap_s=0.0
    )
    narrator.start()
    narrator.signal(Signal("run_start"))
    events = narrator.events()
    try:
        thought = await asyncio.wait_for(anext(events), 2.0)
    finally:
        narrator.close()
        await events.aclose()
    return narrator, thought


async def test_fallback_to_templates_on_timeout():
    narrator, thought = await _first_thought(SlowGenerator())
    assert narrator.source == "template"
    assert thought.stage == "understand"
    assert "How is Agentic UX scored?" in thought.text


async def test_fallback_to_templates_on_error():
    narrator, thought = await _first_thought(FailingGenerator())
    assert narrator.source == "template"


async def test_llm_plan_used_when_ready():
    narrator, thought = await _first_thought(GoodGenerator(), timeout_s=1.0)
    assert narrator.source == "llm"
    assert thought.text == "I'm working out what you need."
