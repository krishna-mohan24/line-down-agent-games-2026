---
status: accepted
date: 2026-12-17
area: 13. Cost and latency
serves: §10 targets, s06
---

# 013. Cost and latency

## Context
§10: first text ≤ 5 s, full answer ≤ 20 s, page ≤ 30 s typed / ≤ 60 s handwritten, ≤ $0.05 per question, ≤ $0.10 per page,
routing ≥ 40% cheaper than all-Pro. The baseline measured p50/p95 6.8 s / 19.0 s with two Flash calls per turn.

## Options
### 1. Flash orchestrator, Pro only where ADR 004 routes it, parallel pages, MINIMAL thinking except handwritten extraction
- Good: Meets the cost targets on paper; pages in parallel keep a 5-page upload near one page's time
- Bad: Pro latency on handwritten pages is the risk to the 60 s target (measured in t61)

### 2. Pro everywhere
- Good: Best quality
- Bad: Breaks the cost targets and the routing story

## Decision
Chosen: **Routed models with parallel pages**, decided by the user on 2026-12-17 (follows from ADRs 002 and 004 and the scaling decision). Same as the Architect's recommendation.

## Consequences
- Orchestrator gets the stable short prompt (skills load on demand, ADR 005); tool results are trimmed to what the agent needs.
- Min 1 instance on agents and backend removes cold starts on stage (ADR 014).
- Tasks: t12, t27
