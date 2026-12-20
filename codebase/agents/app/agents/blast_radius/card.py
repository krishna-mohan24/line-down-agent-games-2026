"""Catalog card for the Line Down agent (internal id blast_radius) (GET /agents/agents)."""

from app.core.config import Settings
from app.registry import AgentCard, StarterPrompt, ToolInfo


def build_card(settings: Settings) -> AgentCard:
    return AgentCard(
        id="blast_radius",
        name="Line Down",
        description="See your exposure, your runway and your leverage before the line stops.",
        icon="radar",
        model=settings.AGENT_MODEL,
        # Client-specific example questions come from the client data (BL-004 serves them); these name no site.
        starter_prompts=[
            StarterPrompt(title="Exposure", prompt="Which vehicles could a disruption at one of our suppliers hit?"),
            StarterPrompt(title="One vehicle", prompt="Which suppliers is one of our vehicles most exposed to?"),
            StarterPrompt(title="Runway", prompt="How long until a production line stops if a supplier stays down?"),
        ],
        tools=[
            ToolInfo(
                name="load_skill",
                label="Loading a skill",
                description="Loads a skill's instructions (SKILL.md) on demand.",
            ),
            ToolInfo(
                name="graph_trace_exposure",
                label="Tracing the supplier map",
                description="Whether a disrupted site reaches our vehicles through confirmed supplier links: "
                "rule-based verdict, paths with evidence, suppliers with no upstream records.",
            ),
            ToolInfo(
                name="doc_extract_links",
                label="Reading the document",
                description="Reads an attached supplier document (typed, scanned or handwritten) and proposes the "
                "supplier links it states, each with its evidence. Proposals are not used until a person approves "
                "them.",
            ),
            ToolInfo(
                name="erp_runway",
                label="Computing the runway from ERP",
                description="How many production days until a vehicle's line stops for parts on a confirmed path from "
                "a disrupted site (on hand, in transit, build rate per part), and the weekly revenue at risk.",
            ),
            ToolInfo(
                name="contract_obligations",
                label="Checking the supplier terms",
                description="What the suppliers on a confirmed path owe us under our standard purchase terms: each "
                "obligation with its clause number and an exact quote, checked against the stored terms. Says when "
                "no clause covers a right.",
            ),
            ToolInfo(
                name="notice_draft",
                label="Drafting a notice",
                description="Drafts a notice to a supplier on a confirmed path, citing clauses by number. It is only "
                "a draft that needs a person's approval: nothing is sent.",
            ),
        ],
    )
