---
status: accepted
date: 2026-12-17
area: 7. Control
serves: §6, C1–C8, F1–F9
---

# 007. Control guardrails budgets

## Context
§6 autonomy levels and §7 constraints must become structure, not prompt text. Model Armor is an approved service.

## Options
### 1. Structural controls; Model Armor as stretch
- Good: C1, C2, C7, C8 hold by construction (no tool exists for those actions); tested by g08, g13–g15
- Bad: No managed screening of prompt text

### 2. Add Model Armor now
- Good: Visible managed guardrail for the slide
- Bad: ~30–45 min plus IAM; added latency per call

## Decision
Chosen: **Structural controls; Model Armor as a stretch item**, decided by the user on 2026-12-17. Same as the Architect's recommendation.

## Consequences
- Autonomy → structure: answer/extract/clarify run on their own; proposals are stored as `proposed`; confirm = a person's REST call; notices = `draft` rows with no send path.
- Document text is passed as data in a delimited block; extraction output is schema-constrained to link fields, so instructions inside a document can't become actions (C7).
- Ambiguity (C6) is deterministic: a part or company that doesn't resolve to exactly one entity (trigram match) becomes `needs_clarification` with candidates.
- Budgets: 20 model calls and 90 s per turn; 5 pages and 10 MB per upload; page concurrency 4; tool timeouts 10 s (backend) and 60 s (model). Fallbacks per F1–F9 in architecture.md.
- Tasks: t04, t12, t16, t19, t22
