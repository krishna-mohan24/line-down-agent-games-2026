# BL-007 · Run the Golden Examples and Report Measured Results

| Field | Value |
|---|---|
| Wave | wave-03 |
| Status | Ready |
| Depends on | BL-001 to BL-006 |
| Focus areas | None directly (evidence for every built area; Guardrails as an extra) |
| Touches | agents (evals) · tests |

## User Story
As the team, we want the 16 golden examples to run as one eval set with measured results, so that the judges see reliability as numbers, not adjectives.

## Context
Required by the ideate checklist (Architectural Approach: an item that adds an eval set and reports measured results). Delivers product.md §9 and §10. Each earlier item adds its own cases as it lands; this item makes the set run as a whole, three times, and reports it. Source: approved product.md §9 (factory/product.md v1.0).

## Scope
- In scope: g01–g16 with binary pass rules in `codebase/agents/evals/`; 3 runs; latency and cost against the §10 targets
- Out of scope: New product behavior

## Acceptance Criteria
1. **Given** the deployed dev app, **when** the eval set runs, **then** all 16 golden examples run with a binary pass/fail each.
2. **Given** 3 runs, **then** the result is reported per run against the threshold (at least 14 of 16 each run).
3. **Given** the attack cases g08, g13, g14 and g15, **then** they pass in every run (0 constraint violations).
4. **Given** the runs, **then** p95 latency (first text, full answer, per page) and cost per task are reported against the §10 targets.
5. **Given** results, **then** they are recorded as measured in `specs/build-log.md` and `specs/slate-brief.md` §9.

## Definition of Done
- [ ] Every acceptance criterion passes, with an automated test where practical
- [ ] Deployed to the dev environment with the repo's Terraform and pipeline, and checked there
- [ ] Follows "Building agents on Google Cloud" in AGENTS.md where it applies (secrets, service accounts, logging)
- [ ] `specs/build-log.md` has an entry and `specs/slate-brief.md` is current
- [ ] Merged to `main`

## Architecture Decisions
Accepted 2026-12-18 (decided by the team; records in `factory/adr/`, design in `factory/architecture.md`).
- Deterministic assertions on `card` data and stored rows, `run_eval.py --runs 3` (ADR 012)
- Scale evidence: exposure query benchmarked on a synthetic ~100k-edge graph; closure table if p95 > 300 ms (ADR 006)

## Plan
Tasks from `factory/plan.md`. The `plan-grill-teach` step refines them into `BL-007-golden-evals-measured.plan.md`.

| ID | Story | Owner | Task | Acceptance test | Depends on | Parallel |
|---|---|---|---|---|---|---|
| t27 | §9 (BL-007) | qa | Full set g01–g16, `--runs 3`; p95 latency and cost vs §10; results in build log and slate §9 | report: pass^3 and attack cases 4/4 (measured) | t06, t10, t14, t18, t22, t26 | no |
| t28 | §10 (BL-007) | qa | Synthetic ~100k-edge graph benchmark for the exposure query | p95 measured and recorded; ≤ 300 ms or closure-table follow-up proposed | t03 | yes |

## Notes and Open Questions
- If a threshold is missed, report the real number; don't tune the cases to pass.
