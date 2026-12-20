---
status: accepted
date: 2026-12-17
area: 1. Workflow or agent, for each job
serves: s01–s06, §4, F6
---

# 001. Workflow or agent per job

## Context
product.md §4 already sorts the jobs: understanding the question and choosing checks, reading documents, matching
clauses and drafting notices need judgment; the exposure trace (BR1, BR2) and runway/revenue (BR5, BR6) must be exact.
F6 (a false "not exposed") is critical, so the verdict can't depend on model wording.

## Options
### 1. Agent for judgment, rules for facts
- Good: Every number and verdict is reproducible and testable; the model can't override them (F6)
- Bad: Two kinds of code to build: backend rules and model steps

### 2. Agent does everything, including the math
- Good: Least code
- Bad: Numbers and verdicts drift between runs; C5 and F6 become prompt hopes

## Decision
Chosen: **Agent for judgment, rules for facts**, decided by the user on 2026-12-17 (with the topology question, area 2). Same as the Architect's recommendation.

## Consequences
- Good: the exposure verdict, paths, runway and revenue come from backend rules; the model only explains them.
- Good: document extraction and clause matching are **single structured LLM calls inside tools**, not open loops (agent-patterns: "single LLM call" for extract/classify).
- Bad: the orchestrator must be told to never restate numbers it didn't get from a tool; the UI shows the tool's card as the authority.
- Tasks: t03, t07, t12, t16
