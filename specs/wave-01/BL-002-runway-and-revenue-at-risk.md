# BL-002 · See How Many Days Until the Line Stops and the Revenue at Stake

| Field | Value |
|---|---|
| Wave | wave-01 |
| Status | Done |
| Depends on | None (shares the seed data with BL-001) |
| Focus areas | Tools & Skills |
| Touches | agents · backend · data |

## User Story
As a supply-chain duty manager, I want to know how many days until the line stops and the revenue at stake, with the inputs shown, so that I know how long we have.

## Context
The "deadline" in the demo's moment 3. Tool calls to ERP data (on hand, in transit, build rate) show the Tools & Skills focus area. Rules BR5 and BR6 in factory/product.md. Source: approved product.md story s04 (factory/product.md v1.0).

## Scope
- In scope: Seeding the ERP extract (on hand, in transit, build rate for the Dearborn line); the runway (BR5) and revenue (BR6) calculations; showing the inputs
- Out of scope: Supplier-held stock (always excluded and stated); live ERP integration

## Acceptance Criteria
1. **Given** confirmed paths to the T1 pickup, **when** the manager asks how long they have, **then** it gives the Dearborn line's runway in days (about 6 with the sample data) and shows on hand, in transit and the build rate it used (g09).
2. **Given** any runway answer, **then** it states that supplier-held stock is not included.
3. **Given** two paths to the same vehicle, **then** weekly revenue at risk is counted once ($210M, not $420M) (g10).
4. **Given** ERP data missing for a part, **then** it says the runway can't be computed for that part and gives no estimate (g11).

## Definition of Done
- [ ] Every acceptance criterion passes, with an automated test where practical
- [ ] Deployed to the dev environment with the repo's Terraform and pipeline, and checked there
- [ ] Follows "Building agents on Google Cloud" in AGENTS.md where it applies (secrets, service accounts, logging)
- [ ] `specs/build-log.md` has an entry and `specs/slate-brief.md` is current
- [ ] Merged to `main`

## Architecture Decisions
Accepted 2026-12-18 (decided by the team; records in `factory/adr/`, design in `factory/architecture.md`).
- Runway and revenue are a backend rule (BR5, BR6) behind `GET /api/erp/runway`; missing data → `days: null` + `missing` (ADR 001, 008)
- ERP is an adapter over seeded tables, replaceable by a real ERP adapter without changing the tool (ADR 005)
- `RunwayCard` shows the inputs from the tool result (ADR 009, 010)

## Plan
Tasks from `factory/plan.md`. The `plan-grill-teach` step refines them into `BL-002-runway-and-revenue-at-risk.plan.md`.

| ID | Story | Owner | Task | Acceptance test | Depends on | Parallel |
|---|---|---|---|---|---|---|
| t07 | s04 | backend | `GET /api/erp/runway` (BR5, BR6, missing data → `days: null` + `missing`) | API tests g09–g11 states; revenue counted once with two paths | t02 | yes |
| t08 | s04 | ai | `erp_runway` tool + `compute-runway` skill | tool tests; card `runway` emitted | t04, t07 | no |
| t09 | s04 | ui | `RunwayCard` (inputs table, exclusion note) | Vitest from fixture | t05 | yes |
| t10 | s04 | qa | g09–g11 cases | pass on compose | t08, t09 | no |

## Notes and Open Questions
- Runway = (on hand + in transit due before stock-out) ÷ daily usage at the build rate; the line's runway is the smallest across parts (BR5). Counted in production days (5/week), shown with one decimal (user, 2026-12-18).
- Wave 1 verifies runway with a test fixture of the after-approval state; the deployed demo shows it once BL-005 lands (user, 2026-12-18).
- Testable with seeded confirmed links before BL-005 exists.
