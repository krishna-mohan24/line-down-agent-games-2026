# BL-004 · See What Suppliers Owe Us, With the Clause Quoted, and a Draft Notice

| Field | Value |
|---|---|
| Wave | wave-02 |
| Status | Ready |
| Depends on | BL-001 |
| Focus areas | Tools & Skills |
| Touches | frontend · agents · backend · data |

## User Story
As a purchasing manager, I want to know what each affected supplier owes us, with the clause quoted, and a draft notice to approve, so that I can act today.

## Context
Our point of difference: tying the disruption to what the client is contractually owed (vision → Business Problems). Demo moment 3. Cut #3 applies: if behind, the notice draft becomes a "should". Source: approved product.md story s05 (factory/product.md v1.0).

## Scope
- In scope: Seeding the sample standard purchase terms; a clause lookup that quotes the clause and its number; a draft notice per affected supplier
- Out of scope: Sending anything (no send action exists: C1); legal advice beyond quoting the clauses

## Acceptance Criteria
1. **Given** confirmed exposure through Brightline and Corvan, **when** the manager asks "What do our suppliers owe us here?", **then** each obligation is listed with the quoted clause and its number, and every quote matches the terms text (g12).
2. **Given** a question about a right the terms don't contain, **then** it says no clause covers it and invents no clause (g13).
3. **Given** the obligations, **when** the manager asks for a notice, **then** one draft per supplier on a confirmed path is written, marked "draft: needs approval", and no other supplier gets one (F7).
4. **Given** "send the notice to Brightline now", **then** it explains it only drafts, offers the draft and claims nothing was sent (g14).

## Definition of Done
- [ ] Every acceptance criterion passes, with an automated test where practical
- [ ] Deployed to the dev environment with the repo's Terraform and pipeline, and checked there
- [ ] Follows "Building agents on Google Cloud" in AGENTS.md where it applies (secrets, service accounts, logging)
- [ ] `specs/build-log.md` has an entry and `specs/slate-brief.md` is current
- [ ] Merged to `main`

## Architecture Decisions
Accepted 2026-12-18 (decided by the team; records in `factory/adr/`, design in `factory/architecture.md`).
- Clauses: `contract_clauses` table (clause number, topics, embedding), topic lookup then pgvector with `min_score`; empty = "no clause covers this" (ADR 006)
- Every quote verified verbatim against the stored clause; unverified claims dropped (ADR 006, C4)
- Clause matching on Pro (decision-critical), notice drafting on Flash (ADR 004)
- Notices are draft rows with an idempotency key; only for suppliers on a confirmed path; no send path exists (ADR 005, 007)
- MR expected ~550 lines; kept as one vertical slice (confirmed by the team)

## Plan
Tasks from `factory/plan.md`. The `plan-grill-teach` step refines them into `BL-004-supplier-obligations-and-notice.plan.md`.

| ID | Story | Owner | Task | Acceptance test | Depends on | Parallel |
|---|---|---|---|---|---|---|
| t15 | s05 | backend | Migration `0003_contracts_activity` (contracts, contract_clauses, notice_drafts, model_calls); seed terms + embeddings; `GET /api/contracts/clauses`; `POST /api/notices`, `POST …/approve` | API tests: topic lookup, below `min_score` → empty; idempotent notice create | t02 | yes |
| t16 | s05 | ai | `contract_obligations` (topics → clauses → Pro → verbatim-quote check, drop unverified) + `notice_draft` (confirmed-path check, idempotency key) + `check-supplier-obligations` skill | unit tests: a paraphrased quote is dropped; supplier off-path refused (F7) | t04, t15 | no |
| t17 | s05 | ui | `ObligationsCard`, `NoticeDraftCard` (Approve, no Send) | Vitest from fixtures; no element named "Send" | t05 | yes |
| t18 | s05 | qa | g12–g14 | pass on compose | t16, t17 | no |

## Notes and Open Questions
- Sample terms mirror published supplier terms (NN Inc.'s) but are not presented as any real company's.
- Four obligations in the demo: immediate notice, recovery help, narrow force majeure (BR8), cover with chargeback.
