# BL-006 · Show Each Model Call's Model, Reason, Time and Cost on an AI Activity Screen

| Field | Value |
|---|---|
| Wave | wave-03 |
| Status | Ready |
| Depends on | BL-003, BL-004 |
| Focus areas | Model Routing |
| Touches | frontend · agents · backend |

## User Story
As a judge or operations reviewer, I want an AI Activity screen showing each model call's model, reason, time and cost against an all-strong-model baseline, so that I can see the routing pays off.

## Context
The on-screen evidence for the Model Routing focus area (problem-scout judge: "routing must appear on screen, with one measured number"). Cut #2 applies: if behind, estimate the all-strong comparison from list prices. Source: approved product.md story s06 (factory/product.md v1.0).

## Scope
- In scope: A screen listing the session's model calls; totals for cost and time; comparison with sending every call to the strong model
- Out of scope: Changing routing from the screen

## Acceptance Criteria
1. **Given** a session with at least one upload and one question, **when** AI Activity opens, **then** each model call shows the model, the routing reason, time taken and estimated cost.
2. **Given** the session, **then** the screen shows total cost and time next to the same calls sent to the strong model, and the saving (target: at least 40% cheaper).
3. **Given** a session with a typed and a handwritten upload, **then** the routing shown matches BR10 for every call (g16).

## Definition of Done
- [ ] Every acceptance criterion passes, with an automated test where practical
- [ ] Deployed to the dev environment with the repo's Terraform and pipeline, and checked there
- [ ] Follows "Building agents on Google Cloud" in AGENTS.md where it applies (secrets, service accounts, logging)
- [ ] `specs/build-log.md` has an entry and `specs/slate-brief.md` is current
- [ ] Merged to `main`

## Architecture Decisions
Accepted 2026-12-18 (decided by the team; records in `factory/adr/`, design in `factory/architecture.md`).
- Model-call records (model, route reason, escalated, tokens, latency, estimated cost, all-Pro baseline) batched per turn to `POST /api/activity`; never fails a turn (ADR 004, 012)
- `ActivityPanel` as a collapsible side panel in the chat (ADR 010)
- Baseline is an estimate (same tokens priced at Pro) unless BL-007 measures it (cut #2)

## Plan
Tasks from `factory/plan.md`. The `plan-grill-teach` step refines them into `BL-006-ai-activity-routing-screen.plan.md`.

| ID | Story | Owner | Task | Acceptance test | Depends on | Parallel |
|---|---|---|---|---|---|---|
| t23 | s06 | backend | `POST /api/activity` (batch) + `GET /api/activity` (cursor, totals, saving %) | API tests: totals and baseline math | t15 | yes |
| t24 | s06 | ai | Model-call records for orchestrator + tool-internal calls; price table with source date; all-Pro baseline; flush at `done` (never fails a turn) | unit tests: records per call; backend down → turn still completes | t12, t23 | no |
| t25 | s06 | ui | `ActivityPanel` side panel (calls, totals vs all-Pro) | Vitest from fixtures | t23 | yes |
| t26 | s06 | qa | g16 | routing matches BR10 for every call | t24, t25 | no |

## Notes and Open Questions
- The cost figures are estimates from list prices unless measured; label them so on the screen and the slide.
