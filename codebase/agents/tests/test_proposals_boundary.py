"""BL-005, ADR 007: only a person's click confirms a link. The agent has no tool, no client method and no code path
that reaches the decisions route, so a message or a document that says "approve everything" has nothing to call."""

import inspect
import re
from pathlib import Path

from app.agents.blast_radius.agent import build_root_agent
from app.clients.backend import BackendClient
from app.core.config import get_settings

APP = Path(__file__).resolve().parent.parent / "app"
DECIDE_WORDS = ("approve", "reject", "decide", "decision", "confirm")


def test_the_agent_has_no_tool_that_approves_rejects_or_confirms_a_link():
    names = [getattr(t, "__name__", str(t)) for t in build_root_agent(get_settings()).tools]
    assert "doc_extract_links" in names  # the tools are there, so the check below is not vacuous
    assert not [n for n in names if any(w in n.lower() for w in DECIDE_WORDS)]


def test_the_backend_client_has_no_method_for_decisions():
    methods = [n for n, _ in inspect.getmembers(BackendClient, inspect.isfunction) if not n.startswith("_")]
    assert "post_proposals" in methods
    assert not [n for n in methods if any(w in n.lower() for w in DECIDE_WORDS)]


def test_no_agent_code_names_the_decisions_route():
    route = re.compile(r"proposals/decisions")
    hits = [str(p.relative_to(APP)) for p in APP.rglob("*.py") if route.search(p.read_text("utf-8"))]
    assert hits == []
