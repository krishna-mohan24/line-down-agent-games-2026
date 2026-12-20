# BL-008 · Demo Scenario Runs on Dev in 1:30, With a Backup Recording

| Field | Value |
|---|---|
| Wave | wave-03 |
| Status | Ready |
| Depends on | BL-005, BL-006, BL-007 |
| Focus areas | None directly (shows all four on stage) |
| Touches | data · frontend · docs |

## User Story
As the team, we want the 3-moment demo to run reliably on the deployed dev app with a backup ready, so that a slow click doesn't cost us the ending.

## Context
Required by the ideate checklist (Overall Presentation: a wave-03 item for the demo path and its backup recording). Delivers product.md §12 and JUDGING rules 8–9. Source: approved product.md §12 (factory/product.md v1.0).

## Scope
- In scope: A reset to the demo's starting state (no NorthRiver links); prompts ready to paste; the typed fallback document; the backup recording; two timed rehearsals
- Out of scope: Slides (written from the slate brief in `slates/`)

## Acceptance Criteria
1. **Given** the dev app reset to the starting state, **when** the 3 moments are run, **then** they finish within 1:30 on the deployed URL, not localhost.
2. **Given** a finished demo run, **when** the reset runs, **then** the app is back to "can't rule it out" for the next run.
3. **Given** handwriting fails live, **then** the typed version of the document is ready and gives the same links.
4. **Given** the demo path works, **then** a backup recording of the full run exists and its location is in slate-brief §10.
5. **Given** two full timed rehearsals with the slides, **then** the times are recorded in slate-brief §11.

## Definition of Done
- [ ] Every acceptance criterion passes, with an automated test where practical
- [ ] Deployed to the dev environment with the repo's Terraform and pipeline, and checked there
- [ ] Follows "Building agents on Google Cloud" in AGENTS.md where it applies (secrets, service accounts, logging)
- [ ] `specs/build-log.md` has an entry and `specs/slate-brief.md` is current
- [ ] Merged to `main`

## Architecture Decisions
Accepted 2026-12-18 (decided by the team; records in `factory/adr/`, design in `factory/architecture.md`).
- Default sizing kept (min 0 instances): warm both services a few minutes before presenting to avoid a cold start (ADR 016)
- `POST /api/admin/demo-reset` restores the starting state, behind the access gate (ADR 011)

## Plan
Tasks from `factory/plan.md`. The `plan-grill-teach` step refines them into `BL-008-demo-path-and-backup.plan.md`.

| ID | Story | Owner | Task | Acceptance test | Depends on | Parallel |
|---|---|---|---|---|---|---|
| t29 | §12 (BL-008) | devops | Demo path on dev: reset, warm-up of both services before presenting (ADR 016), paste-ready prompts, typed fallback, backup recording, 2 timed rehearsals | 3 moments ≤ 1:30 on the dev URL; recording location in slate §10; times in §11 | t27 | no |

## Notes and Open Questions
- Switch to the recording if the live app stalls for more than 10 s (JUDGING rule 9).
