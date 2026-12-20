"""Builds the Blast Radius root: one ADK `Agent` with tools (ADR 002), ADK single-agent mode.

    blast_radius  Agent(AGENT_MODEL, tools=[load_skill, graph_trace_exposure, erp_runway, doc_extract_links,
                  contract_obligations, notice_draft]); the answer author. doc_extract_links and the two BL-004 tools
                  make their own model calls (doc_extract.py, obligations.py). No tool can send anything (C1).

It runs with thinking minimized and no thought summaries, Gemini safety settings at their defaults, and model-call
logging callbacks. Limits (max_llm_calls, timeout) are applied by the API layer's RunConfig. As a root agent it sees
the session's conversation, so follow-ups ("and the other vehicle?") work without extra state.
"""

from __future__ import annotations

from google.adk.agents import Agent
from google.genai import types

from app.agents.blast_radius.obligations import contract_obligations, notice_draft
from app.agents.blast_radius.prompts import build_instruction
from app.agents.blast_radius.skills import load_skill, skill_catalog
from app.agents.blast_radius.tools import doc_extract_links, erp_runway, graph_trace_exposure
from app.agents.callbacks import log_model_end, log_model_start
from app.core.config import Settings
from app.core.genai import gemini, thinking_config

AGENT_NAME = "blast_radius"


def build_root_agent(settings: Settings) -> Agent:
    return Agent(
        name=AGENT_NAME,
        model=gemini(settings.AGENT_MODEL),
        description="Traces a supplier disruption to the vehicles it can reach and the runway before the line stops.",
        instruction=build_instruction(skill_catalog()),
        tools=[
            load_skill,
            graph_trace_exposure,
            erp_runway,
            doc_extract_links,
            contract_obligations,
            notice_draft,
        ],
        # safety_settings are left unset on purpose: Gemini's defaults apply.
        generate_content_config=types.GenerateContentConfig(
            temperature=0.2,
            max_output_tokens=1536,
            thinking_config=thinking_config(settings),
        ),
        before_model_callback=log_model_start,
        after_model_callback=log_model_end,
    )
