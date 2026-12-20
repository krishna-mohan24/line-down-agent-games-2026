---
status: accepted
date: 2026-12-17
area: 12. Observability and evals
serves: §9 g01–g16, launch thresholds, §10, s06
---

# 012. Observability and deterministic evals

## Context
Given: structured logs to Cloud Logging, traces to Cloud Trace (OpenTelemetry) for every model and tool call; the
the existing callbacks already log model start/end. Open: how a golden example passes (§9: binary rules, 3 runs).

## Options
### 1. Deterministic assertions on card payloads and stored rows
- Good: Cheap, repeatable, no judge drift; matches §9's binary rules
- Bad: Free text checked only by keywords

### 2. LLM-as-judge
- Good: Handles wording
- Bad: Cost per run, drift, needs its own validation

### 3. Hybrid
- Good: Tone checks on notices
- Bad: More moving parts

## Decision
Chosen: **Deterministic assertions**, decided by the user on 2026-12-17. Observability backend accepted (given by the hackathon rules (agent-games-profile); fit for this case checked by the Architect on 2026-12-17).

## Consequences
- `agents/evals/blast_radius_cases.jsonl` (g01–g16) + extend `run_eval.py`: asserts on `card` data (verdict, path count, runway days, $210M, clause numbers) and on DB state via the backend (0 confirmed links without a decision); `--runs 3`; reports pass^3, p95 latency and cost per task against §10.
- Scale evidence: a synthetic graph (~100k edges) benchmark for the exposure query.
- Tasks: t27, t28
