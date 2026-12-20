"""Blast Radius: does a supplier disruption reach our vehicles? Registered in app/registry.py.

Copy this folder to build another agent (see codebase/agents/README.md, "Add your own agent").
"""

from app.agents.blast_radius.agent import AGENT_NAME, build_root_agent
from app.agents.blast_radius.card import build_card
from app.agents.blast_radius.cards import extract_cards
from app.agents.blast_radius.stages import STAGES
from app.agents.blast_radius.tools import summarize_step
from app.registry import AgentSpec

SPEC = AgentSpec(
    id="blast_radius",
    card=build_card,
    build_root_agent=build_root_agent,
    stages=STAGES,
    answer_author=AGENT_NAME,
    card_extractor=extract_cards,
    step_summarizer=summarize_step,
)
