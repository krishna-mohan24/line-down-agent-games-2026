"""ADK event stream → protocol events (steps, answer text deltas, sources, usage) and narrator signals.

The adapter is duck-typed over ADK's `Event` (it only reads `author`, `partial`, `content.parts[*]`,
`usage_metadata`, `error_code`, `error_message`), so tests can feed it small hand-built objects and an ADK upgrade only
has to keep those attribute names.

Rules:

* **Tool steps are real events.** A `function_call` part opens a `step` with status `running` (keyed by the call id);
  the `function_response` with the same id closes it with `done` (or `error` if the tool returned `{"error": ...}`).
  Function calls in *partial* events are ignored (they may lack ids); ADK repeats them in the final event.
* **Agent steps.** When the author changes, the previous agent's step is closed and a new one opened, but only for
  authors listed in `agent_labels`.
* **Answer text** comes only from `answer_author` (the agent whose text is the answer). In SSE streaming mode ADK
  yields `partial=True` chunks (deltas) and then one `partial=False` event holding the full text; the final event only
  contributes whatever the partials did not already stream, so text is never duplicated. Text from other authors
  (e.g. a research sub-agent's notes) is internal and never streamed. Thought parts (`part.thought=True`) are never
  streamed.
* **Sources** are pulled from tool responses by an injected `SourceExtractor` (the agent knows its tool shapes, the
  adapter does not).
* **Cards** (ADR 009) are pulled from tool responses by an injected `CardExtractor`, only when the tool step is
  `done`, and emitted right after that step's `done` event with the step id as the card id. The card's data is the
  tool result verbatim, so verdicts and numbers on screen never depend on the model's wording.
* **Usage** is summed from `usage_metadata` of non-partial events (one per model call).
* **Signals** (`run_start`, `tool_start`, `tool_end`, `agent_start`, `agent_end`, `answer_start`) are reported to an
  optional `on_signal` callback; the thought narrator consumes them.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable, Mapping
from typing import Any, Protocol

from app.streaming.protocol import Card, CardEvent, ProtocolEvent, Source, Step, StepEvent, TextEvent, Usage
from app.streaming.stages import Signal

log = logging.getLogger(__name__)

# One citation or a comma-separated group: [1], [1, 2], [1,2,3]. Not markdown links ("[1](url)") or reference
# definitions ("[1]: https://..."); a citation before a colon ("two cues [1]:") still counts.
_CITATION = re.compile(r"\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\](?!\(|:[ \t]*\S+://)")


def cited_numbers(text: str) -> set[int]:
    """Every source number cited in the text."""
    return {int(n) for group in _CITATION.findall(text) for n in group.split(",")}


class SourceExtractor(Protocol):
    def __call__(self, tool_name: str, response: Mapping[str, Any]) -> list[Source]: ...


class CardExtractor(Protocol):
    def __call__(self, tool_name: str, response: Mapping[str, Any]) -> list[Card]: ...


class StepSummarizer(Protocol):
    def __call__(self, tool_name: str, response: Mapping[str, Any]) -> str | None: ...


class AgentRunError(Exception):
    """The model or ADK reported an error inside the event stream."""

    def __init__(self, code: str, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


def no_sources(tool_name: str, response: Mapping[str, Any]) -> list[Source]:
    return []


def no_cards(tool_name: str, response: Mapping[str, Any]) -> list[Card]:
    return []


def default_summary(tool_name: str, response: Mapping[str, Any]) -> str | None:
    """Generic step summary: the error message, or "N results" for a list result."""
    if response.get("error"):
        err = response["error"]
        return str(err.get("message") if isinstance(err, Mapping) else err)[:160]
    for key in ("results", "items"):
        if isinstance(response.get(key), list):
            n = len(response[key])
            return f"{n} result{'s' if n != 1 else ''}"
    return None


def _now_ms() -> int:
    return int(time.time() * 1000)


def _truncate_args(args: Mapping[str, Any] | None, limit: int = 300) -> dict[str, Any] | None:
    if not args:
        return None
    out: dict[str, Any] = {}
    for key, value in dict(args).items():
        if isinstance(value, str) and len(value) > limit:
            value = value[:limit] + "…"
        out[key] = value
    return out


class AdkStreamAdapter:
    def __init__(
        self,
        *,
        answer_author: str,
        source_extractor: SourceExtractor = no_sources,
        card_extractor: CardExtractor = no_cards,
        step_summarizer: StepSummarizer = default_summary,
        tool_labels: Mapping[str, str] | None = None,
        agent_labels: Mapping[str, str] | None = None,
        on_signal: Callable[[Signal], None] | None = None,
        clock_ms: Callable[[], int] = _now_ms,
    ) -> None:
        self.answer_author = answer_author
        self._extract_sources = source_extractor
        self._extract_cards = card_extractor
        self._summarize = step_summarizer
        self._tool_labels = dict(tool_labels or {})
        self._agent_labels = dict(agent_labels or {})
        self._on_signal = on_signal
        self._clock_ms = clock_ms

        self._steps: dict[str, Step] = {}  # insertion-ordered: the step list of this turn
        self._current_author: str | None = None
        self._ended_authors: set[str] = set()
        self._answer_final_parts: list[str] = []
        self._answer_streamed = ""  # text streamed by partials since the last final event
        self._answer_started = False
        self._sources: dict[int, Source] = {}
        self._cards: list[Card] = []
        self.usage = Usage()
        self._started = False

    # ----------------------------------------------------------------------------------------------- public API

    @property
    def answer_text(self) -> str:
        return "".join(self._answer_final_parts) + self._answer_streamed

    @property
    def steps(self) -> list[Step]:
        return list(self._steps.values())

    @property
    def sources(self) -> list[Source]:
        """Every source seen in tool responses this turn, ordered by `n`."""
        return [self._sources[n] for n in sorted(self._sources)]

    @property
    def cards(self) -> list[Card]:
        """Every card emitted this turn, in order."""
        return list(self._cards)

    def start(self) -> None:
        """Call once before the first event: emits the `run_start` signal."""
        if not self._started:
            self._started = True
            self._signal(Signal("run_start"))

    def process(self, event: Any) -> list[ProtocolEvent]:
        """Translate one ADK event into zero or more protocol events."""
        self.start()
        author = getattr(event, "author", None) or ""
        if author == "user":
            return []

        out: list[ProtocolEvent] = []
        partial = bool(getattr(event, "partial", False))

        error_code = getattr(event, "error_code", None)
        content = getattr(event, "content", None)
        parts = list(getattr(content, "parts", None) or [])
        if error_code and not parts:
            # The raw model message goes to the logs only; the user gets a short, fixed one.
            log.warning(
                "model_error", extra={"error_code": str(error_code), "detail": getattr(event, "error_message", None)}
            )
            retryable = str(error_code).upper() in {"UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED"}
            raise AgentRunError(
                code=f"model_{str(error_code).lower()}",
                message="The model is busy. Try again shortly." if retryable else "The model could not answer this.",
                retryable=retryable,
            )

        if author and author != self._current_author:
            out.extend(self._switch_author(author))

        if not partial:
            self._add_usage(getattr(event, "usage_metadata", None))

        text_chunks: list[str] = []
        has_function_call = False
        for part in parts:
            fc = getattr(part, "function_call", None)
            fr = getattr(part, "function_response", None)
            if fc is not None:
                has_function_call = True
                if not partial:
                    out.extend(self._on_function_call(fc))
            elif fr is not None:
                out.extend(self._on_function_response(fr))
            else:
                text = getattr(part, "text", None)
                if text and not getattr(part, "thought", False):
                    text_chunks.append(text)

        if text_chunks and author == self.answer_author:
            out.extend(self._on_answer_text("".join(text_chunks), partial))
        elif text_chunks and not partial and not has_function_call and author in self._agent_labels:
            # A non-answer agent produced its final text (e.g. a research sub-agent's notes): it is done.
            out.extend(self._end_agent(author))
        return out

    def finish(self) -> list[ProtocolEvent]:
        """Call after the stream ends: closes the open agent step and any tool step that never got a response."""
        out: list[ProtocolEvent] = []
        if self._current_author:
            out.extend(self._end_agent(self._current_author))
        now = self._clock_ms()
        for step in self._steps.values():
            if step.status == "running":
                step.status = "error" if step.kind == "tool" else "done"
                step.ended_at = now
                if step.kind == "tool":
                    step.summary = "No result"
                out.append(StepEvent(step=step.model_copy()))
        return out

    def cited_sources(self) -> list[Source]:
        """Sources whose number the answer cites, as [n], [n][m] or a group like [1, 2] (models write all three)."""
        cited = cited_numbers(self.answer_text)
        return [s for s in self.sources if s.n in cited]

    # ----------------------------------------------------------------------------------------------- internals

    def _signal(self, signal: Signal) -> None:
        if self._on_signal is not None:
            self._on_signal(signal)

    def _switch_author(self, author: str) -> list[ProtocolEvent]:
        out: list[ProtocolEvent] = []
        if self._current_author:
            out.extend(self._end_agent(self._current_author))
        self._current_author = author
        self._signal(Signal("agent_start", name=author))
        if author in self._agent_labels and author not in self._steps:
            step = Step(
                id=f"agent-{author}",
                kind="agent",
                name=author,
                label=self._agent_labels[author],
                status="running",
                started_at=self._clock_ms(),
            )
            self._steps[step.id] = step
            out.append(StepEvent(step=step.model_copy()))
        return out

    def _end_agent(self, author: str) -> list[ProtocolEvent]:
        if author in self._ended_authors:
            return []
        self._ended_authors.add(author)
        self._signal(Signal("agent_end", name=author))
        step = self._steps.get(f"agent-{author}")
        if step is None or step.status != "running":
            return []
        step.status = "done"
        step.ended_at = self._clock_ms()
        return [StepEvent(step=step.model_copy())]

    def _on_function_call(self, fc: Any) -> list[ProtocolEvent]:
        name = getattr(fc, "name", None) or "tool"
        call_id = getattr(fc, "id", None) or f"{name}-{len(self._steps) + 1}"
        if call_id in self._steps:
            return []
        args = dict(getattr(fc, "args", None) or {})
        step = Step(
            id=call_id,
            kind="tool",
            name=name,
            label=self._tool_labels.get(name, name.replace("_", " ").capitalize()),
            status="running",
            args=_truncate_args(args),
            started_at=self._clock_ms(),
        )
        self._steps[call_id] = step
        self._signal(Signal("tool_start", name=name, args=args))
        return [StepEvent(step=step.model_copy())]

    def _on_function_response(self, fr: Any) -> list[ProtocolEvent]:
        name = getattr(fr, "name", None) or "tool"
        call_id = getattr(fr, "id", None)
        step = self._steps.get(call_id) if call_id else None
        if step is None:  # no id: pair with the oldest running step of the same tool
            step = next((s for s in self._steps.values() if s.name == name and s.status == "running"), None)
        if step is None or step.status != "running":
            return []
        response = getattr(fr, "response", None) or {}
        if not isinstance(response, Mapping):
            response = {"result": response}
        step.status = "error" if response.get("error") else "done"
        step.ended_at = self._clock_ms()
        step.summary = self._summarize(name, response)
        out: list[ProtocolEvent] = [StepEvent(step=step.model_copy())]
        if step.status == "done":
            for source in self._extract_sources(name, response):
                existing = self._sources.get(source.n)
                # Keep the first snippet for a number; later chunks of the same article only fill gaps.
                if existing is None or (not existing.snippet and source.snippet):
                    self._sources[source.n] = source
            for i, card in enumerate(self._extract_cards(name, response)):
                card = card.model_copy(update={"id": step.id if i == 0 else f"{step.id}-{i + 1}"})
                self._cards.append(card)
                out.append(CardEvent.from_card(card))
        self._signal(Signal("tool_end", name=name))
        return out

    def _on_answer_text(self, text: str, partial: bool) -> list[ProtocolEvent]:
        if partial:
            delta = text
            self._answer_streamed += text
        else:
            streamed = self._answer_streamed
            if not streamed:
                delta = text
            elif text.startswith(streamed):
                delta = text[len(streamed) :]
            else:
                # The final text disagrees with what was streamed (should not happen). Keep what the user saw.
                delta = ""
                text = streamed
            self._answer_final_parts.append(text)
            self._answer_streamed = ""
        if not delta:
            return []
        if not self._answer_started:
            self._answer_started = True
            self._signal(Signal("answer_start", name=self.answer_author))
        return [TextEvent(delta=delta)]

    def _add_usage(self, usage_metadata: Any) -> None:
        if usage_metadata is not None:
            self.usage = self.usage.add(Usage.from_metadata(usage_metadata))
