---
status: accepted
date: 2026-12-17
area: 2. Agent topology
serves: s01–s06, §4
---

# 002. Single orchestrator with tools

## Context
One persona asks free-form questions that map to four skills. The notes in (agents/app/agents/helpdesk/agent.py)
record that ADK `AgentTool` sub-agents run in their own runner, so their tool steps and sources disappear from the
chat stream. Live step progress is a judged trust feature (Agentic UX).

## Options
### 1. One orchestrator agent (Flash) with tools
- Good: Every step visible in the stream; fewest hops; one prompt to evaluate
- Bad: One prompt carries all skills (mitigated by on-demand skills, ADR 005)

### 2. Supervisor with specialist sub-agents
- Good: Clear separation; reads well on a slide
- Bad: Sub-agent steps hidden from the stream; more hops, latency and cost

### 3. Fixed ADK Workflow per question type
- Good: Predictable
- Bad: A workflow, not an agent; weakens 'why agentic'

## Decision
Chosen: **One orchestrator agent (Flash) with tools**, decided by the user on 2026-12-17. Same as the Architect's recommendation.

## Consequences
- Good: model calls that need a different model (extraction, clause matching, notice) run inside tools, so routing is per step and logged (ADR 004).
- Good: registered as a second agent `blast_radius` in `agents/app/registry.py`; the existing chat endpoint, narrator, adapter and SSE stay unchanged.
- Bad: per-turn cap of 12 model calls (`MAX_LLM_CALLS`) must cover orchestrator + tool-internal calls; raised to 20 for this agent.
- Tasks: t04
