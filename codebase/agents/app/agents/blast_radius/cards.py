"""CardExtractor for Blast Radius (ADR 009): tool results the UI shows verbatim as cards.

The adapter calls it only for tool steps that finished `done` and fills in the card id (the step id).
"""

from collections.abc import Mapping
from typing import Any

from app.streaming.protocol import Card, CardKind

# tool → (card kind, a key every valid result has)
CARD_KINDS: dict[str, tuple[CardKind, str]] = {
    "graph_trace_exposure": ("exposure", "verdict"),
    "erp_runway": ("runway", "parts"),
    "doc_extract_links": ("link_proposals", "items"),
    "contract_obligations": ("obligations", "items"),
    "notice_draft": ("notice_draft", "body"),
}


def extract_cards(tool_name: str, response: Mapping[str, Any]) -> list[Card]:
    kind, required = CARD_KINDS.get(tool_name, (None, ""))
    if kind is None or response.get("error") or required not in response:
        return []
    if tool_name == "contract_obligations" and not (
        response.get("items") or response.get("no_clause") or response.get("dropped_unverified")
    ):
        return []  # no confirmed exposure: nothing to show but the answer's words (no empty card)
    data = {k: v for k, v in response.items() if k != "assistant_note"}  # a hint for the model, not for the card
    return [Card(kind=kind, data=data)]
