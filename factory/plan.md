# Plan: Blast Radius

Small, testable tasks. `/build` routes each task by its owner: `ai`, `backend`, `ui`, `qa`, `devops`.
A task is ready when all its dependencies are done. Ready tasks with different owners run in parallel.
The local environment, CI and the deployed baseline were already in place, so there is no setup task, and no
mock-mode API: the UI builds against the `card` contract with fixtures (t05).

| ID | Story | Owner | Task | Acceptance test | Depends on | Parallel |
|---|---|---|---|---|---|---|
| t01 | s02 (BL-003) | devops | **Moved into BL-003 (user, 2026-12-18): no work without a backlog item.** **Changed by ADR 016:** no sizing change (default). Private documents bucket + backend `objectAdmin` on it; `models.strong` → `STRONG_MODEL` (pinned Gemini Pro ID checked in Model Garden) | `terraform fmt/validate`, `policy_check` 0 errors; plan shows only the bucket, IAM binding and env var; after CI apply `/api/health` ok | — | yes |
| t02 | s01 | backend | Migration `0002_domain` (nodes, edges with `source_ref` (ADR 017), documents, link_proposals, inventory, shipments, production_plans, `pg_trgm`) + seed Apex sample data + `POST /api/admin/demo-reset` | `alembic upgrade head` on compose; seed counts as expected; reset twice = same state | — | yes |
| t03 | s01 | backend | `POST /api/graph/exposure` (recursive CTE, BR1 verdict, paths with evidence, unknowns) + `GET /api/entities/resolve` (trigram) | API tests for the three verdicts (g01–g03 states); cycle and depth-cap tests | t02 | no |
| t04 | s01 | ai | Remove the original Help Desk agent (folder, registration, its tests and eval cases; generic streaming tests move to a test-only fixture agent); `blast_radius` agent: registry entry, orchestrator prompt, `skills/` + `load_skill`, `graph_trace_exposure` tool + `trace-exposure` skill, `card` event in protocol + adapter, `document_ids` on `ChatRequest`, 20-call cap | adapter test: tool result → `card` event verbatim; tool tests for error hints; local run answers g01 | t03 (contract; stub until merged) | yes |
| t05 | s01 | ui | `card` in `protocol.ts`, SSE parser and reducer; `ExposureCard`; Blast Radius as the default agent | Vitest: SSE `card` parsed; card renders each verdict from fixtures | — | yes |
| t06 | s01 | qa | `blast_radius_cases.jsonl` g01–g03 + card assertions in `run_eval.py` | g01–g03 pass on compose | t04, t05 | no |
| t07 | s04 | backend | `GET /api/erp/runway` (BR5, BR6, missing data → `days: null` + `missing`) | API tests g09–g11 states; revenue counted once with two paths | t02 | yes |
| t08 | s04 | ai | `erp_runway` tool + `compute-runway` skill | tool tests; card `runway` emitted | t04, t07 | no |
| t09 | s04 | ui | `RunwayCard` (inputs table, exclusion note) | Vitest from fixture | t05 | yes |
| t10 | s04 | qa | g09–g11 cases | pass on compose | t08, t09 | no |
| t11 | s02 | backend | `POST /api/documents` (multipart, MIME sniff, 10 MB / 5 pages, sha256 dedupe, PDF → PNG pages, GCS), `GET …/pages/{n}`, `POST/GET …/proposals` | API tests: caps → 422 (F8), dedupe returns same id, page bytes served | t01, t02 | yes |
| t12 | s02 | ai | `doc_extract_links`: Flash-Lite triage → Flash or Pro → validate (schema, entity resolution, confidence) → one escalation to Pro; pages in parallel (4); model-call records; `read-tracing-document` skill | unit tests with recorded model responses: typed → Flash, handwritten → Pro, failed validation → escalated; unresolved part → `needs_clarification` | t03, t11 | no |
| t13 | s02 | ui | `Composer` attach + upload client; `LinkProposalsCard` read-only (page image + evidence box, or quote: cut #1; statuses) | Vitest: upload flow with mocked API; card renders proposals fixture | t05, t11 | yes |
| t14 | s02 | qa | Sample documents (typed, handwritten, unclear part) with expected links; g04–g06 | extraction ≥ 90% typed, ≥ 80% handwritten, 0 invented companies (measured) | t12, t13 | no |
| t15 | s05 | backend | Migration `0003_contracts_activity` (contracts, contract_clauses, notice_drafts, model_calls); seed terms + embeddings; `GET /api/contracts/clauses`; `POST /api/notices`, `POST …/approve` | API tests: topic lookup, below `min_score` → empty; idempotent notice create | t02 | yes |
| t16 | s05 | ai | `contract_obligations` (topics → clauses → Pro → verbatim-quote check, drop unverified) + `notice_draft` (confirmed-path check, idempotency key) + `check-supplier-obligations` skill | unit tests: a paraphrased quote is dropped; supplier off-path refused (F7) | t04, t15 | no |
| t17 | s05 | ui | `ObligationsCard`, `NoticeDraftCard` (Approve, no Send) | Vitest from fixtures; no element named "Send" | t05 | yes |
| t18 | s05 | qa | g12–g14 | pass on compose | t16, t17 | no |
| t19 | s03 | backend | `POST /api/proposals/decisions` (batch 1–50, one transaction, conditional update, approved → `edges` with provenance, `upstream_known`) | API tests: double approve → per-item 409; reject leaves no edge; exposure changes after approval | t11 | yes |
| t20 | s03 | ai | Clarifying question from `needs_clarification` candidates; re-check proposal status from the backend; next-turn behavior after approval | tool/prompt tests; g07 locally | t12, t19 | no |
| t21 | s03 | ui | Approve / reject / approve-all, clarification chips; sends a follow-up turn after a decision | Vitest: decisions call batched once; chips resolve candidates | t13, t19 | yes |
| t22 | s03 | qa | g07, g08, g15 | pass on compose; 0 confirmed links without a decision | t20, t21 | no |
| t23 | s06 | backend | `POST /api/activity` (batch) + `GET /api/activity` (cursor, totals, saving %) | API tests: totals and baseline math | t15 | yes |
| t24 | s06 | ai | Model-call records for orchestrator + tool-internal calls; price table with source date; all-Pro baseline; flush at `done` (never fails a turn) | unit tests: records per call; backend down → turn still completes | t12, t23 | no |
| t25 | s06 | ui | `ActivityPanel` side panel (calls, totals vs all-Pro) | Vitest from fixtures | t23 | yes |
| t26 | s06 | qa | g16 | routing matches BR10 for every call | t24, t25 | no |
| t27 | §9 (BL-007) | qa | Full set g01–g16, `--runs 3`; p95 latency and cost vs §10; results in build log and slate §9 | report: pass^3 and attack cases 4/4 (measured) | t06, t10, t14, t18, t22, t26 | no |
| t28 | §10 (BL-007) | qa | Synthetic ~100k-edge graph benchmark for the exposure query | p95 measured and recorded; ≤ 300 ms or closure-table follow-up proposed | t03 | yes |
| t29 | §12 (BL-008) | devops | Demo path on dev: reset, warm-up of both services before presenting (ADR 016), paste-ready prompts, typed fallback, backup recording, 2 timed rehearsals | 3 moments ≤ 1:30 on the dev URL; recording location in slate §10; times in §11 | t27 | no |

## Stories in build order
1. **wave-01:** BL-001 s01: t02–t06 (also removes the original Help Desk agent) · BL-002 s04: t07–t10
2. **wave-02:** BL-003 s02: t01, t11–t14 · BL-004 s05: t15–t18
3. **wave-03:** BL-005 s03: t19–t22 (start as soon as BL-003 merges) · BL-006 s06: t23–t26 · BL-007: t27, t28 · BL-008: t29

## Size check (about 400 changed lines per MR, the plugin's guide)
Estimates, including tests; seed data files are counted separately.
| BL | Estimate | Note |
|---|---|---|
| BL-001 | ~900 lines | over the guide: the agent skeleton, `card` protocol and the first schema land here |
| BL-002 | ~350 | |
| BL-003 | ~700 | over: upload, PDF pages, triage/escalation |
| BL-004 | ~550 | over: second migration + verification |
| BL-005 | ~400 | |
| BL-006 | ~350 | |
| BL-007, BL-008 | ~200 each | |
`specs/README.md` sizes a backlog item as a 1–3 hour vertical slice for a pair with an AI agent (`specs/README.md`), and the
profile says the repo's rules win. Splitting these by layer would break the vertical-slice rule.
