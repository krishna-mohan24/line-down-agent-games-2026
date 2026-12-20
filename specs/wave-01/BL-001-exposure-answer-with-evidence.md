# BL-001 · Ask If a Disruption Hits a Vehicle and Get an Honest, Evidenced Answer

| Field | Value |
|---|---|
| Wave | wave-01 |
| Status | Done |
| Depends on | None |
| Focus areas | Knowledge Graphs |
| Touches | frontend · agents · backend · data · infra |

## User Story
As a supply-chain duty manager, I want to ask whether a disruption affects a vehicle and get an honest answer with its evidence, so that I know if we're hit.

## Context
The first question of the demo, and the thin path for wave-01: chat → agent → the seeded supplier map → an answer. It replaces the original Help Desk demo as the team's agent. See [vision.md → Demo Scenario](../vision.md#demo-scenario), moment 1. Source: approved product.md story s01 (factory/product.md v1.0).

## Scope
- In scope: Removing the original Help Desk agent, its tests and eval cases (user, 2026-12-18; the shared knowledge-base plumbing stays); seeding the sample supplier map (Apex Motors, NorthRiver, Brightline, Corvan, T1 pickup); the three verdicts (BR1); the path list with evidence (BR2); deployed end to end to dev
- Out of scope: Adding links from documents (BL-003, BL-005); runway and revenue (BL-002)

## Acceptance Criteria
1. **Given** no confirmed path from NorthRiver to the T1 pickup, and Brightline and Corvan have no upstream records, **when** the manager asks "Does the NorthRiver fire affect our pickup?", **then** the answer is "can't rule it out" and names Brightline and Corvan as missing records (g01).
2. **Given** confirmed paths exist, **when** the question is asked, **then** each path (plant → tier-1 supplier → part → vehicle) is listed with the evidence for each link (g02).
3. **Given** a vehicle that is fully mapped with no path to the plant, **when** asked, **then** the answer is "not exposed" with the reason (g03).
4. **Given** any exposure question, **when** the agent works, **then** the answer streams with step progress, and the verdict follows BR1 even if the model's wording disagrees (F6).

## Definition of Done
- [ ] Every acceptance criterion passes, with an automated test where practical
- [ ] Deployed to the dev environment with the repo's Terraform and pipeline, and checked there
- [ ] Follows "Building agents on Google Cloud" in AGENTS.md where it applies (secrets, service accounts, logging)
- [ ] `specs/build-log.md` has an entry and `specs/slate-brief.md` is current
- [ ] Merged to `main`

## Architecture Decisions
Accepted 2026-12-18 (decided by the team; records in `factory/adr/`, design in `factory/architecture.md`).
- Topology: one Flash orchestrator `blast_radius` with tools on Google ADK (ADR 002, 003)
- Verdict, paths and unknowns are a backend rule: one recursive query over confirmed `edges`, depth ≤ 6, cycle check; the model only explains (ADR 001, 006)
- Schema: `nodes`/`edges` property graph + ERP and staging tables, migration `0002_domain`, trigram index for entity matching (ADR 008)
- Skills as SKILL.md folders loaded on demand by `load_skill` (ADR 005)
- New SSE event `card` {id, kind, data}: the UI shows tool results verbatim (ADR 009, 010)
- No infra change in this item: t01 moved into BL-003 (user, 2026-12-18); sizing stays the default (ADR 016)
- Every link shows its evidence: ERP-sourced links carry `edges.source_ref` (ADR 017, user, 2026-12-18)
- Any site name works; NorthRiver is not seeded (product BR1a, user, 2026-12-18)
- MR expected ~900 lines; kept as one vertical slice (confirmed by the team)

## Plan
Tasks from `factory/plan.md`. The `plan-grill-teach` step refines them into `BL-001-exposure-answer-with-evidence.plan.md`.

| ID | Story | Owner | Task | Acceptance test | Depends on | Parallel |
|---|---|---|---|---|---|---|
| t02 | s01 | backend | Migration `0002_domain` (nodes, edges, documents, link_proposals, inventory, shipments, production_plans, `pg_trgm`) + seed Apex sample data + `POST /api/admin/demo-reset` | `alembic upgrade head` on compose; seed counts as expected; reset twice = same state | — | yes |
| t03 | s01 | backend | `POST /api/graph/exposure` (recursive CTE, BR1 verdict, paths with evidence, unknowns) + `GET /api/entities/resolve` (trigram) | API tests for the three verdicts (g01–g03 states); cycle and depth-cap tests | t02 | no |
| t04 | s01 | ai | `blast_radius` agent: registry entry, orchestrator prompt, `skills/` + `load_skill`, `graph_trace_exposure` tool + `trace-exposure` skill, `card` event in protocol + adapter, `document_ids` on `ChatRequest`, 20-call cap | adapter test: tool result → `card` event verbatim; tool tests for error hints; local run answers g01 | t03 (contract; stub until merged) | yes |
| t05 | s01 | ui | `card` in `protocol.ts`, SSE parser and reducer; `ExposureCard`; Blast Radius as the default agent | Vitest: SSE `card` parsed; card renders each verdict from fixtures | — | yes |
| t06 | s01 | qa | `blast_radius_cases.jsonl` g01–g03 + card assertions in `run_eval.py` | g01–g03 pass on compose | t04, t05 | no |

## Notes and Open Questions
- The verdict must be rule-based (product.md F6). How is the Architect's call.
- BL-002 uses the same seed data: whoever merges first owns the seed, and the other rebases on it.
