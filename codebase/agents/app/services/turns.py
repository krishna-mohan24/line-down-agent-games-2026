"""Per-turn records kept in ADK session state, so a reloaded chat can be rebuilt without re-parsing ADK events.

`state["title"]`              first user message, ≤60 chars (set when the session is created)
`state["turns"][message_id]`  {question, answer, steps, cards, sources, suggestion, created_at}
Thoughts are ephemeral and never stored.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

TITLE_CHARS = 60
MAX_TURNS = 100


def make_title(message: str) -> str:
    text = " ".join(message.split())
    return text if len(text) <= TITLE_CHARS else text[: TITLE_CHARS - 1].rstrip() + "…"


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def iso_from_epoch(seconds: float | None) -> str | None:
    if not seconds:
        return None
    return datetime.fromtimestamp(seconds, tz=UTC).isoformat()


def ordered_turns(state: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    turns = state.get("turns") or {}
    if not isinstance(turns, dict):
        return []
    return sorted(turns.items(), key=lambda kv: str(kv[1].get("created_at") or ""))


def history_text(state: dict[str, Any], last: int = 2, answer_chars: int = 400) -> str:
    """A short transcript of the last turns, for follow-up questions ("tell me more")."""
    lines: list[str] = []
    for _, turn in ordered_turns(state)[-last:]:
        lines.append(f"User: {turn.get('question', '')}")
        answer = str(turn.get("answer", ""))
        lines.append(f"Assistant: {answer[:answer_chars]}{'…' if len(answer) > answer_chars else ''}")
    return "\n".join(lines)


def with_turn(state: dict[str, Any], message_id: str, turn: dict[str, Any]) -> dict[str, Any]:
    """Return a new `turns` dict with this turn added (oldest dropped beyond MAX_TURNS)."""
    turns = dict(ordered_turns(state))
    turns[message_id] = turn
    if len(turns) > MAX_TURNS:
        turns = dict(list(turns.items())[-MAX_TURNS:])
    return turns


def messages_from_state(state: dict[str, Any]) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    for message_id, turn in ordered_turns(state):
        created = turn.get("created_at")
        messages.append(
            {"id": f"{message_id}-user", "role": "user", "text": turn.get("question", ""), "created_at": created}
        )
        messages.append(
            {
                "id": message_id,
                "role": "assistant",
                "text": turn.get("answer", ""),
                "steps": turn.get("steps", []),
                "cards": turn.get("cards", []),
                "sources": turn.get("sources", []),
                "suggestion": turn.get("suggestion"),
                "created_at": created,
            }
        )
    return messages
