---
status: accepted
date: 2026-12-17
area: 4. Models
serves: s02, s05, s06, BR10, §10 cost targets, F9
---

# 004. Model routing triage and escalation

## Context
Given: Google Cloud-hosted Gemini through Vertex AI only, ADC with the service's own account, pinned versions, names from
environment variables. Open: how routing decides. BR10 requires typed pages → fast model, handwritten and
decision-critical steps → strong model, each shown with reason, time and cost against an all-strong baseline (s06).
Model Routing is an assigned focus area, so the decision must be real work, not a fixed mapping.

## Options
### 1. Flash-Lite triage + validation escalation to Pro
- Good: Real per-item decision with a reason; escalation catches Flash mistakes; triage costs ~$0.0002 per page
- Bad: One extra cheap call per page; two code paths to test

### 2. Static rule from user-supplied tags
- Good: Simplest
- Bad: 'Just an if-statement'; the user does the routing

### 3. Flash first, escalate on failure only
- Good: Cheapest on typed pages
- Bad: Handwritten pages always pay a wasted Flash call and the latency

## Decision
Chosen: **Flash-Lite triage + validation escalation to Pro**, decided by the user on 2026-12-17. Same as the Architect's recommendation.

## Consequences
- Routes: orchestrator → `AGENT_MODEL` (gemini-3.5-flash, pinned) · page triage and thought narrator → `LIGHT_MODEL` (gemini-3.5-flash-lite) · typed page → Flash · handwritten page → `STRONG_MODEL` (current Gemini Pro; exact pinned version checked in Vertex Model Garden in t01, never guessed) · clause matching → Pro (decision-critical) · notice draft → Flash.
- Escalation: if a Flash extraction fails validation (schema invalid, company not resolvable, confidence < 0.6), re-run that page on Pro once; logged with reason `escalated: <why>`. Triage failure → Pro (safe default).
- Every call writes a model-call record (model, route reason, tokens, latency, estimated cost and all-Pro baseline cost) from a price table with its source date.
- Bad: the all-Pro baseline is an estimate (same tokens priced at Pro) unless BL-007 re-runs it (cut #2 allows the estimate).
- Tasks: t01, t12, t24
