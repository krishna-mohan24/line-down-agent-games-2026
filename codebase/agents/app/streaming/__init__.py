"""Reusable streaming package: SSE protocol, ADK adapter, thought narrator and merge.

    protocol.py     the wire format of POST /agents/chat/stream (one Pydantic model per SSE event)
    adk_adapter.py  ADK events → protocol events, plus signals for the narrator
    stages.py       how a workflow declares its stages, and the signals that move the narrator between them
    narrator.py     the "thinking" panel: one light-model call plans short thoughts, released on real signals
    merge.py        one ordered stream from the agent run and the narrator, with heartbeats

Nothing in here knows about a specific agent; any agent registered in `app/registry.py` gets the same experience.

Honesty note: the `thought` events are a short model-generated *plan of the steps*, released as the real steps happen.
They are not chain-of-thought. The `step` events are real ADK tool and agent events.
"""
