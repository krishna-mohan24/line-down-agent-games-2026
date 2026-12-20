"""Small hand-built stand-ins for ADK events (the adapter is duck-typed over these attributes), and a test-only
fixture agent (researcher → writer, with sources and a card) that exercises the generic streaming, narrator and API
code independently of the real agents."""

from __future__ import annotations

from collections.abc import Mapping
from types import SimpleNamespace
from typing import Any

from app.registry import AgentCard, AgentSpec, ToolInfo
from app.streaming.protocol import Card, Source
from app.streaming.stages import Stage, any_of, on_agent, on_agent_end, on_run_start, on_tool


def text_part(text: str, thought: bool = False) -> SimpleNamespace:
    return SimpleNamespace(text=text, thought=thought, function_call=None, function_response=None)


def call_part(call_id: str, name: str, args: dict[str, Any]) -> SimpleNamespace:
    fc = SimpleNamespace(id=call_id, name=name, args=args)
    return SimpleNamespace(text=None, thought=False, function_call=fc, function_response=None)


def response_part(call_id: str, name: str, response: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(
        text=None,
        thought=False,
        function_call=None,
        function_response=SimpleNamespace(id=call_id, name=name, response=response),
    )


def event(author: str, *parts: Any, partial: bool = False, usage: tuple[int, int] | None = None) -> SimpleNamespace:
    um = None
    if usage:
        um = SimpleNamespace(prompt_token_count=usage[0], candidates_token_count=usage[1], thoughts_token_count=0)
    return SimpleNamespace(
        author=author,
        partial=partial,
        content=SimpleNamespace(parts=list(parts)),
        usage_metadata=um,
        error_code=None,
        error_message=None,
    )


SEARCH_RESPONSE = {
    "query": "agentic ux",
    "found": True,
    "results": [
        {
            "n": 1,
            "slug": "agentic-ux",
            "title": "Agentic UX",
            "url": "https://x/agentic-ux",
            "score": 0.9,
            "content": "Judges score trust features, transparency and control.",
        },
        {
            "n": 2,
            "slug": "judging",
            "title": "How judging works",
            "url": None,
            "score": 0.7,
            "content": "Five categories scored 1 to 5.",
        },
    ],
}


def fixture_script() -> list[SimpleNamespace]:
    """A typical researcher → writer run of the fixture agent in SSE streaming mode."""
    return [
        event("researcher", call_part("c1", "search_knowledge", {"query": "agentic ux"}), usage=(100, 10)),
        event("researcher", response_part("c1", "search_knowledge", SEARCH_RESPONSE)),
        event("researcher", text_part("- trust features [1]\n"), partial=True),
        event("researcher", text_part("- trust features [1]\nSources: [1] Agentic UX"), usage=(300, 40)),
        event("writer", text_part("Agentic UX is scored "), partial=True),
        event("writer", text_part("on trust features [1]."), partial=True),
        event("writer", text_part("Agentic UX is scored on trust features [1]."), usage=(200, 20)),
    ]


# ------------------------------------------------------------------------------------------- the fixture agent

FIXTURE_ID = "fixture"

FIXTURE_STAGES = [
    Stage("understand", "Understand", "Work out the question", on_run_start(), ("Working on {question}…",)),
    Stage("search", "Search", "Search the knowledge base", on_tool("search_knowledge"), ("Searching “{query}”…",)),
    Stage("read", "Read", "Read an article", on_tool("get_article"), ("Reading…",)),
    Stage("compose", "Compose", "Write the answer", any_of(on_agent_end("researcher"), on_agent("writer")), ("…",)),
]


def fixture_sources(tool_name: str, response: Mapping[str, Any]) -> list[Source]:
    if tool_name != "search_knowledge" or response.get("error"):
        return []
    return [
        Source(n=r["n"], title=r["title"], url=r.get("url"), snippet=r.get("content", ""), slug=r.get("slug"))
        for r in response.get("results") or []
    ]


def fixture_cards(tool_name: str, response: Mapping[str, Any]) -> list[Card]:
    if tool_name != "search_knowledge" or response.get("error"):
        return []
    return [Card(kind="exposure", data=dict(response))]


def fixture_summary(tool_name: str, response: Mapping[str, Any]) -> str | None:
    if response.get("error"):
        return str(response["error"].get("message"))
    results = response.get("results") or []
    return f"{len(results)} passages from {len({r.get('slug') for r in results})} articles"


def _fixture_card(settings: Any) -> AgentCard:
    return AgentCard(
        id=FIXTURE_ID,
        name="Fixture",
        description="Test-only agent.",
        icon="bot",
        model=settings.AGENT_MODEL,
        tools=[ToolInfo(name="search_knowledge", label="Searching the knowledge base", description="Test tool.")],
    )


def _fixture_root(settings: Any) -> Any:
    from google.adk.agents import Agent

    return Agent(name="writer", model=settings.AGENT_MODEL, instruction="Test only; never called.")


FIXTURE_SPEC = AgentSpec(
    id=FIXTURE_ID,
    card=_fixture_card,
    build_root_agent=_fixture_root,
    stages=FIXTURE_STAGES,
    answer_author="writer",
    source_extractor=fixture_sources,
    card_extractor=fixture_cards,
    step_summarizer=fixture_summary,
    agent_labels={"researcher": "Researching", "writer": "Writing"},
)
