# Build Log

Append-only record of how the solution was built: decisions, results and turning points, written by the team's
AI coding agents (and people) as they work. Newest entry at the bottom. It feeds the slate and the judges' Q&A.
Format and rules: see "Capture as you build" in [../AGENTS.md](../AGENTS.md).

<!-- Example entry (delete once you have real ones)

## 2026-12-18 10:40 · Claude Code · Intake agent retrieves policy clauses
- **Asked:** make the intake agent check requests against the purchasing policy.
- **Built:** `codebase/agents/app/agents/intake/`; policy PDFs chunked into Cloud SQL (pgvector), top-5 retrieval.
- **Decided:** pgvector over Vertex AI Search, because we already run Cloud SQL and need SQL joins with requests.
- **Problem → fix:** answers cited the wrong section; added section titles to each chunk.
- **Result:** 18 of 20 test requests cite the right clause (measured, `codebase/agents/evals/`).
- **Slate:** focus area Agentic RAG (built); architecture: Cloud SQL + pgvector, Gemini embeddings.
-->

## 2026-12-14 16:40 · Claude Code · Corporate brand theme replaces the Gemini look
- **Asked:** rebrand the UI (Poppins, Miracle palette, sharper geometry, neutral icons) so it no longer mimics Google / Gemini, without changing layouts, flows or components.
- **Built:** `codebase/frontend/src/styles/{tokens,index,animations}.css` (brand palette + role tokens, radius tokens 10/8/6px, Poppins, border-based surfaces); `Icon.tsx` now renders Lucide via the same snake_case names; `SparkleMark`/`GradientText` → `AssistantMark`/`BrandText`; ~30 components swapped pill radii and tonal fills for tokens; new favicon; `src/test/icons.test.tsx`.
- **Decided:** filled buttons and links use Medium Blue `#2368a0` (white text 5.9:1), not Light Blue, because white on `#00aae7` is 2.6:1; Light Blue is the focus / active / selected accent. Muted body text is Dark Grey mixed 70/30 with Black (5.2:1) since `#8c8c8c` alone is 3.4:1. Agent-card `icon` contract unchanged (names mapped in the UI). Code blocks keep a system monospace font. Made by Claude Code; not yet reviewed by the team.
- **Problem → fix:** three icon names were missed by the first sweep and fell back to the bot icon; the new test scans the source for icon names and fails on any unmapped one.
- **Result:** typecheck, lint, build and 23/23 Vitest tests pass (measured locally). Home, composer, error card, menu and gallery checked in light and dark in the browser; streamed answers, sources, step cards and agent cards not seen (agents service not running).
- **Slate:** §6 Agentic UX · Agentic UX, Overall Presentation.

## 2026-12-14 17:20 · Claude Code · Pre-merge sanity check of the rebrand; agent icons fixed
- **Asked:** sanity-check the rebrand branch: cosmetic changes only, and teams can still add their own agents and test them in the chat UI.
- **Built:** `codebase/frontend/src/components/ui/Icon.tsx` now resolves any Lucide icon name on demand (`lucide-react/dynamic`) after its static map, plus ~25 common Material Symbols aliases; 2 more tests in `src/test/icons.test.tsx`; icon wording in `codebase/docs/api-contracts.md`, `codebase/frontend/README.md`, `codebase/agents/README.md`, `codebase/agents/app/registry.py`.
- **Decided:** the review found one regression the rebrand introduced: agent-card icons outside a ~45-name map showed a bot icon, where before any Material Symbols name worked. Fixed with on-demand Lucide icons rather than a bigger static map, so a new agent's icon still needs no frontend change. Cost: +40 KB gzipped initial JS (259 → 299 KB, measured) and ~2,500 small icon chunks in `dist/`. Made by Claude Code; the team can choose a static-only map instead.
- **Result:** diff against `main` reviewed line by line: frontend styling, docs and specs only; no logic, routing, state, API or backend change. A temporary second agent (registry + card only, icon `shopping_cart`) appeared in the nav, picker and suggested prompts and answered with real tool steps and sources, with no frontend change; then removed. Typecheck, lint, Prettier, build and 25/25 tests pass (measured locally).
- **Slate:** §6 Agentic UX · Agentic UX; §9 trade-offs · Architectural Approach.

## 2026-12-14 18:05 · Claude Code · Shared access-password gate on the UI and every API
- **Asked:** a simple authentication layer: one static password on the whole UI, checked by the backend, with every HTTP route protected, so a leaked URL can't be abused; make it a required practice for every team.
- **Built:** `app/core/auth.py` (signed HMAC token + deny-by-default pure-ASGI `AuthGate`, identical copies) in `codebase/backend/api` and `codebase/agents`; `backend/api/app/api/routes/auth.py` (`/api/auth/login|logout|session`); agents `BackendClient` sends a 5-minute Bearer token; frontend `features/auth/` (sign-in screen, gate around the router, 401 → sign-in, Sign out in Settings & help); Terraform secret `ag-app-password` (random placeholder version) + `APP_PASSWORD` env on backend and agents; CI job `deploy:app-password`; compose/.env.example; docs in `api-contracts.md`, READMEs, `AGENTS.md`, the Copilot instructions and the `team-setup` skill.
- **Decided (by the team):** the password is the masked, hidden, protected Mars CI/CD variable `APP_PASSWORD`, which CI copies into Secret Manager (not Terraform-generated, so the team picks it); sign-in lasts 7 days; `/api/health` and `/agents/health` stay public; AGENTS.md now requires the gate. **Decided (Claude Code):** cookie over a header token (HttpOnly, no token in JS); key derived from the password (rotation signs everyone out); fail closed when unset; the module is duplicated rather than adding `ag-common` to agents, with a shared test vector keeping the copies identical. Turned down: IAP (needs an OAuth client, CloudOps and a Google account per judge), per-user accounts.
- **Problem → fix:** Cloud Run reads `latest` only when a revision starts, so on a changed password the CI job rolls both services with `--update-labels app-password-version=N` (confirmed in the gcloud source that it copies to the revision template); `template[0].labels` is in `ignore_changes` so Terraform doesn't fight it.
- **Result (measured locally):** backend 33/33, agents 52/52, frontend 27/27 tests; typecheck, lint, Prettier, ruff, `terraform validate`, `policy_check` (0 errors) clean; the CI script dry-run against a stub gcloud covered unset/short/missing-secret/changed/unchanged. With docker compose: anonymous `/api/*`, `/agents/*` and the docs → 401 (also direct on 8080/8081); health → 200; a streamed chat answered with sources, its agent→backend calls 200 with Bearer; the UI showed the sign-in screen, rejected a wrong password, kept the `/explore` deep link, and signed out. **Not verified:** the cloud pipeline and Terraform plan (not pushed).
- **Known limits:** the static UI bundle (no data, no secrets) still downloads; no per-person identity.
- **Slate:** §7 security and operations, §8 guardrails · Architectural Approach; §6 trust · Agentic UX.

## 2026-12-14 18:40 · Claude Code · Sanity check of the access gate: eval runner and WebSocket gaps fixed
- **Asked:** sanity-check the access-password change, fix anything needed, and run it locally.
- **Built:** `AuthGate` (both identical copies of `app/core/auth.py`) now also gates WebSockets (closes with 1008 without a valid token) and passes only the lifespan scope through; `codebase/agents/evals/run_eval.py` signs its requests with a Bearer token from `APP_PASSWORD`; agents README (curl example, docs link, eval command), agents `.env.example` comment, frontend README sign-in line; WebSocket test in `backend/api/tests/test_auth.py`.
- **Problem → fix:** the review found that the eval runner would have got 401 on every case (AGENTS.md requires evals after each prompt/tool/model change), and that any WebSocket route a team added later would have skipped the deny-by-default gate. Both are fixed. Reviewed and found fine: CI job order on first deploy and on rotation, self-healing if the placeholder secret version is recreated, exact-match public paths (no `..`/encoded bypass), the SameSite=Strict cookie when the app is opened from a cross-site link.
- **Result (measured locally):** backend 34/34, agents 52/52, frontend 27/27 tests; `policy_check` 0 errors. Eval set through the gate on the compose stack: cited-source accuracy 8/8, not-found 2/2, errors 0/10, latency p50/p95 6.78/19.02 s, first text p50 4.14 s, ~4,894 tokens per turn (`evals/run_eval.py`).
- **Slate:** §8 guardrails · Architectural Approach; §9 trade-offs · Architectural Approach.

## 2026-12-14 18:50 · Claude Code · Sign-in link (#access=) for the access gate
- **Asked:** let people open the app straight from a URL that carries the password; without it, show the sign-in screen as before.
- **Built:** `codebase/frontend/src/features/auth/store.ts` reads `#access=<URL-encoded password>` once, removes it from the address bar before the request, and signs in through the existing `POST /api/auth/login`; 4 tests in `src/test/auth.test.tsx`; one bullet in `codebase/README.md` ("Access control"). No backend, infra or CI change.
- **Decided:** a URL fragment instead of the query parameter first asked for (confirmed by the team): a fragment is never sent to the server, so the password stays out of the load balancer logs (`sample_rate = 1`) and the Cloud CDN in front of the frontend bucket. A wrong link doesn't end a still-valid session. A second check during the link sign-in (React StrictMode) waits for it instead of racing. Known limit: a link is the password, and some browsers keep the original URL in history.
- **Result (measured locally):** frontend 31/31 tests, typecheck and lint clean. In the browser, signed out: `/explore#access=<local password>` opened the Agents page and left `/explore` in the address bar; a wrong link showed "That sign-in link's password isn't right."; no container log contained `access=`.
- **Slate:** §6 easy to use · Agentic UX; §7 security · Architectural Approach.

## 2026-12-17 21:18 · Claude Code · Platform set up, deployed and run locally
- **Asked:** set up the repo, deploy the baseline and run it locally.
- **Built:** platform code set up in the repo (MR !2); the old root `infra/` smoke test removed (Terraform now in `codebase/infra/`, same state bucket and prefix). CI/CD variables `TF_VAR_network`, `TF_VAR_subnetwork` and `APP_PASSWORD` added in Mars by the team. `codebase/docker/postgres/init.sh` made executable.
- **Problem → fix:** `deploy:app-password` failed because the first password was under 12 characters; the team replaced it and retried. Locally, Postgres exited 126 (`init.sh: bad interpreter: Permission denied`) on Docker Desktop for macOS because the script was mounted without an execute bit; fixed with mode 755 and a fresh local volume.
- **Result (measured):** pipeline preflight, validate, policy, 6 test jobs, plan and apply passed; `ag-app-password` version 2 stored and backend and agents rolled. On https://<lb-ip>.nip.io the certificate is ACTIVE, `/api/health` and `/agents/health` return ok, `/agents/agents` returns 401 before sign-in, and a signed-in Help Desk question streamed an answer with sources (4 steps, 3.1 s, seen by the team). The local stack (`dev.py up`) passes the same health and 401 checks, and the local chat answered (seen by the team).
- **Slate:** §7 architecture on Google Cloud · Architectural Approach; §10 demo (live URL) · Overall Presentation.

## 2026-12-17 23:22 · Claude Code · Product spec approved: Blast Radius vision and 3-wave backlog
- **Asked:** run Product Owner discovery from problem-scout's problem statement and decisions (D1–D3), pre-filled for the team to confirm, and write the specs before the architecture review.
- **Built:** `specs/vision.md`; `specs/wave-01/` BL-001 and BL-002, `specs/wave-02/` BL-003 and BL-004, `specs/wave-03/` BL-005 to BL-008; slate-brief §1–3. The working spec stays outside `specs/` (factory/product.md v1.0).
- **Decided (confirmed by the team):** name Blast Radius; two personas, with the duty manager playing both on stage; 6 must stories with a cut order (evidence as a quoted snippet → estimated routing comparison → notice becomes "should"); demo compressed to 3 moments in 1:30; constraints C1–C8; 16 golden examples, at least 14/16 in each of 3 runs, attacks always pass; latency and cost targets (product targets; `/architect` decides how to meet them); 3 waves, starting BL-005 as soon as BL-003 merges. How routing decides was moved to `/architect` by the team. BL-007 (evals) and BL-008 (demo path) were added because the ideate checklist requires them; they deliver confirmed §9 and §12.
- **Result:** nothing built or measured yet. Open: the team verifies the APQC baseline on apqc.org; source links for Ford, Exiger and NN Inc.; sample documents to prepare and test (D3).
- **Slate:** §1–3 · Solution Approach, Business Case; §4 KPIs (planned) · Business Case.

## 2026-12-18 00:01 · Claude Code · Architecture decided: 15 decisions, design and 29-task plan
- **Asked:** act as the Architect; record the given areas, check they fit our case, decide the rest; efficient schema and APIs; a scalable application.
- **Built:** factory/adr/001–015, factory/architecture.md (approved), factory/plan.md; "Architecture Decisions" and "Plan" sections in BL-001 to BL-008; vision constraints updated. No code yet.
- **Decided (confirmed by the team):** one Flash orchestrator with tools on Google ADK over a supervisor (sub-agent steps would vanish from the stream); routing by Flash-Lite triage + escalation to Pro over a static rule; supplier graph as nodes/edges in Postgres with one recursive query, proposals in a separate table so unapproved links can't be traversed, over typed tables or BigQuery graph; a clause table with verbatim-quote checks over reusing knowledge chunks; SKILL.md skills loaded on demand; one generic `card` SSE event + REST approvals (no approve or send tool); backend multipart upload with parallel page extraction over signed URLs + jobs (scale path recorded); Cloud SQL `db-custom-1-3840` with a connection budget and min 1 / max 10 instances over the default sizing; Model Armor deferred (C7 enforced structurally); deterministic evals on card data; AI Activity as a side panel; BL-001/003/004 kept as single vertical slices despite ~550–900-line MRs.
- **Decided (by the Architect, approved with the architecture):** given areas accepted after a fit check (Cloud Run, Gemini on Vertex AI, Cloud SQL + pgvector, Terraform via CI, Secret Manager, access gate, Cloud Logging/Trace); the backend owns the documents bucket; caps of 5 pages / 10 MB per upload and 20 model calls per turn; `/api/admin/demo-reset`; infra sizing as its own MR.
- **Problem → fix:** the default `db-f1-micro` (~25 connections) is below what the backend alone can open (3 × 10); fixed by the tier change and pool budget.
- **Result:** traceability check found no gaps (every must story, constraint, failure mode and target maps to a decision and a component). Nothing measured yet.
- **Slate:** §7 architecture on Google Cloud, §8 logical architecture, §9 trade-offs (planned) · Architectural Approach; §3 solution · Solution Approach.

## 2026-12-18 00:02 · Claude Code · Infrastructure sizing reverted to the default
- **Asked:** replace the scaling decision with the default sizing.
- **Built:** factory/adr/016 (supersedes 014's sizing and 013's min-instance note; 014's deploy path stays); architecture.md, plan.md (t01 narrowed, t29 warm-up), BL-001, BL-007, BL-008 updated.
- **Decided (by the team):** keep `db-f1-micro`, min 0 / max 3 instances and the default connection pools, over right-sizing (about $2–3/day). The Architect had recommended right-sizing.
- **Result:** known limits, recorded and not claimed: ~25 database connections (the backend's pools can exceed it under load) and cold starts after idle, handled by a warm-up before the demo. Scale path documented (ADR 014's option + managed connection pooling). The documents bucket and `STRONG_MODEL` stay in t01.
- **Slate:** §7 architecture on Google Cloud, §9 trade-offs · Architectural Approach.

## 2026-12-18 00:10 · Claude Code · Wave 1 questions settled before building
- **Asked:** build wave 1 with the software factory; ask every doubt first; no assumptions, no deviation from the hackathon rules.
- **Built:** factory/product.md v1.1, factory/adr/017, factory/plan.md, BL-001, BL-002 and BL-003 updated. No code yet.
- **Decided (by the team):** t01 (documents bucket, `STRONG_MODEL`) moves into BL-003, because AGENTS.md allows no work without a backlog item and the Pro model ID must come from the project's Model Garden (public docs list only `gemini-3-pro-preview`); the original Help Desk agent is removed in BL-001 (knowledge-base plumbing stays); runway in production days with one decimal; any site name works and NorthRiver is not seeded; the sample dataset (840/day × $50,000 → $210M/week; hood 6.0 and cross-member 7.0 production days; C3 crossover for "not exposed"); `edges.source_ref` for ERP evidence (ADR 017); specs go to Mars in their own MR first; plans written with plan-grill-teach checkpoints.
- **Result:** nothing built or measured yet.
- **Slate:** §2–4 sample data · Business Case; §9 trade-offs · Architectural Approach.

## 2026-12-18 06:00 · Claude Code (FantasticSeven /build) · BL-001: exposure answer with evidence, product renamed Line Down
- **Asked:** build wave 1 with the software factory; then rename the user-facing title to "Line Down" with its tagline, commit and push with an MR.
- **Built:** migration `0002_domain`, ORM models, idempotent Apex sample seed, `POST /api/admin/demo-reset`, `POST /api/graph/exposure` (recursive CTE, BR1 verdict) and `GET /api/entities/resolve` in `codebase/backend/`; the Line Down agent (`codebase/agents/app/agents/blast_radius/`: `load_skill`, `graph_trace_exposure`, skill `trace-exposure`) replacing Help Desk, plus the generic `card` stream event; `CardRenderer`, `ExposureCard` and the real turn time in `codebase/frontend/`; evals `codebase/agents/evals/blast_radius_cases.jsonl`.
- **Decided (by the user):** BR1b, a vehicle with no parts recorded is "can't rule it out"; C6a, ask for an unnamed site or unclear vehicle instead of guessing; display name Line Down (internal id `blast_radius` kept so the API and saved chats don't change).
- **Problem → fix:** the agent invented a site ("fire") when none was named → prompt, skill and a tool backstop now ask (QA Q1); "C3" alone gave a bare 404 → the 404 now carries the nearest names (Q2); follow-up suggestions proposed questions no tool can answer → limited to the agent's tools; the thinking label showed 36 ms for a 4.8 s answer → shows the turn's real time.
- **Result:** measured on the local stack with Gemini 3.5 Flash, 3 runs: 15/15 eval answers pass (g01–g03, two ask-don't-guess cases); first text p50 2.8 s / p95 5.7 s (target ≤ 5 s missed at p95), full answer p50 4.2 s / p95 6.9 s; about 4,900 input tokens per turn. Tests: backend 49, agents 56 (+1 skipped without ADC), frontend 41, all passing.
- **Slate:** §4 KPIs · Business Case; §6 trust · Agentic UX; §9 Knowledge Graphs, Tools & Skills · Architectural Approach.

## 2026-12-18 06:30 · Claude Code (FantasticSeven /build) · BL-002: runway and revenue at risk
- **Asked:** finish wave 1 tonight and open the MRs; decide open questions with the recommendation and log them for review.
- **Built:** `GET /api/erp/runway` (`codebase/backend/api/app/services/runway.py`, `routes/erp.py`): day-by-day simulation in production days over the parts on a confirmed path; the `erp_runway` tool and `compute-runway` skill; `RunwayCard`; evals g09–g11 (two-turn cases); `ResilientGemini` in `codebase/agents/app/core/genai.py`.
- **Decided:** runway fields the contract left open (`missing` may be `qty_per_vehicle`, revenue null without a confirmed path); `days_text` added by the tool so the model quotes one decimal (conductor, logged for the user's review).
- **Problem → fix:** Gemini streaming returned `MALFORMED_RESPONSE` on some calls and some calls stalled for 70+ s → one non-streaming retry on malformed output and a retry when no output arrives within 8 s; the narrator's plan was truncated at 300 tokens → 700.
- **Result:** measured on the local stack, Gemini 3.5 Flash, 3 runs: 24/24 eval answers pass, 0 errors (before the fix: 1 error in 24); first text p50 3.1 s / p95 7.5 s (target ≤ 5 s missed; one stuck call gave 19.2 s), full answer p50 4.9 s / p95 8.7 s. Tests: backend 55, agents 66 (+1 skipped without ADC), frontend 49.
- **Slate:** §4 KPIs · Business Case; §6 trust · Agentic UX; §9 trade-offs · Architectural Approach.

## 2026-12-18 13:50 · Claude Code (FantasticSeven /build) · BL-003: document to proposed links
- **Asked:** build wave 2 as well; decide open questions with the recommendation and log them for review.
- **Built:** private documents bucket + backend IAM and `STRONG_MODEL` (`codebase/infra/storage_documents.tf`, `variables.tf`); migration `0003_proposal_fields`; `POST /api/documents`, pages and proposals routes, local/GCS storage (`codebase/backend/api/app/services/{documents,storage}.py`); `doc_extract_links` with Flash-Lite triage → Flash or Pro, validation and one escalation (`codebase/agents/app/agents/blast_radius/doc_extract.py`); attach in the Composer and `LinkProposalsCard`; sample documents and evals g04–g06.
- **Decided (conductor, logged for review):** `gemini-3.1-pro-preview` as the strong model (the only Pro ID the project answers, read-only probe); model calls logged as structured events until BL-006; new companies proposed with no id; part lookup also by part number.
- **Problem → fix:** stalled Flash streams made question turns slow (first text p95 26 s) → hedged requests: a second identical request after 2.5 s without output, first one wins (fired on ~9% of calls); Vertex rejected `maxItems` in the schema → limit in code; answers printed LaTeX arrows → prompt rule.
- **Result:** measured on the local stack, 3 runs: 39/39 eval answers, 0 errors; typed 3/3 links (Flash, ~4 s, $0.002/page), handwritten-style 2/2 (Pro, ~13 s, $0.016/page), 0 invented companies; question first text p50 3.0 s / p95 3.6 s; document turns ≤ 18 s. Tests: backend 62, agents 77 (+1 skipped), frontend 58. Terraform: fmt, validate, policy_check 0 errors (plan not run locally).
- **Slate:** §4 KPIs · Business Case; §6 trust · Agentic UX; §9 Model Routing, Multimodal Agents · Architectural Approach.

## 2026-12-18 14:30 · Claude Code · BL-003: documents bucket keeps its files
- **Asked:** remove the 30-day delete on the documents bucket (it would destroy the evidence behind approved links).
- **Built:** `codebase/infra/storage_documents.tf`: no lifecycle delete, versioning on, 90-day soft delete, `force_destroy = false`; infra README updated.
- **Decided:** keep files instead of expiring them (BR2, BR3 evidence); confirmed by the user. Option turned down: a longer timed delete.
- **Result:** `policy_check` 0 errors; Terraform `fmt` and `validate` not run locally (terraform not installed), CI runs them. Nothing applied.
- **Slate:** §6 trust · Agentic UX.

## 2026-12-18 15:30 · Claude Code · BL-004: supplier obligations, clause quotes and draft notices
- **Asked:** merge BL-004 onto main after !5-!7, with all domain data entering through APIs.
- **Built:** `contract_obligations` and `notice_draft` tools with the `check-supplier-obligations` skill (`codebase/agents/app/agents/blast_radius/obligations.py`); migration `0004_contracts` (contracts, contract_clauses, notice_drafts, `nodes.terms_contract_id` FK); `GET /api/contracts/clauses`, `POST/GET /api/notices`, `POST /api/notices/{id}/approve`; `POST /api/ingest/terms`; `ObligationsCard` and `NoticeDraftCard` (Approve, no Send); evals g12-g14 and g14-off-path.
- **Decided (user):** the purchase terms enter through `POST /api/ingest/terms` (a `terms.json` in the client data pack), not a migration. **Decided (conductor, logged for review):** the `demo_data` migrations and the starter-prompts feature are left out of this MR (both loaded client data through Alembic, which ADR 018 replaced); clause matching defaults to Pro (ADR 004) with `CLAUSE_MODEL` to switch it; `min_score` 0.70; the four tier-1 suppliers share one contract.
- **Problem -> fix:** the branch was built on the pre-ADR-018 BL-003 and conflicted in 34 files with main; recorded a merge of main (no force-push) and re-applied only BL-004's own changes on main's tree; tests now build their data through the ingest service (`tests/support.py`).
- **Result:** after the rebuild (local, measured 2026-12-18): backend 78, agents 87 (+1 skipped), frontend 64 passed; ruff and typecheck clean; loader on the client pack twice: terms 8 clauses / 4 suppliers, then 0 changed. Evals g12-g14 were measured before the rebuild (QA, real Vertex, 3 runs): 12/12 pass, 0 invented clauses; g12 first text 16-20 s against the 5 s target (the Pro clause call is 10-18 s); not re-run on the rebuilt branch.
- **Slate:** §4 KPIs, §6 trust · Agentic UX; §9 Tools & Skills · Architectural Approach.

## 2026-12-18 17:00 · Claude Code · BL-005: plan
- **Asked:** "start the BL-005 plan and questions".
- **Built:** `specs/wave-03/BL-005-clarify-and-approve-links.plan.md`; item Notes updated. No code yet.
- **Decided (user, 2026-12-18):** (1) a clarification is answered with candidate chips on the card, the choice travels on the decision call as `resolution.part_id`; (2) approval never sets `upstream_known` implicitly: a per-supplier checkbox "this lists all of <supplier>'s suppliers", default off; (3) a company the document names that the map lacks becomes a `site` node on approval (reused when the name matches exactly), marked "new to the map"; (4) the approver is a self-declared name asked once in the UI. Options turned down: re-extraction from chat, a separate resolve endpoint, the architecture's "any approved link sets upstream_known", fixed label, real accounts.
- **Decided (assumptions, labeled in the plan):** per-item buttons plus "Approve all ready (N)"; a follow-up turn after a decision; `resolution` is `part_id` only and must be a stored candidate; an edge that already exists gives `already_in_map`; the evals act as the person through the REST route.
- **Found:** a clarified part is stored on the proposal only; edges have no part column, so the answer will not change a verdict. Expected: no migration, no infra.
- **Slate:** §6 trust · Agentic UX; §9 Knowledge Graphs with Human-in-the-loop · Architectural Approach.

## 2026-12-18 19:30 · Claude Code · BL-005: decisions route, card controls and evals
- **Asked:** "Continue" (build BL-005 from the plan).
- **Built:** `POST /api/proposals/decisions` (`routes/proposals.py`, `services/proposals.py`, `schemas/proposals.py`): per-item results, one transaction, row lock, edge with provenance, site node create-or-reuse, `upstream_complete` only when ticked; demo reset also removes nodes created from proposals; agent prompt and skill wording (only a person approves, re-check after a decision, `PROMPT_VERSION` .10); `LinkProposalsCard` buttons, part chips, upstream checkbox, name field, "Approve all ready (N)", one follow-up turn (`cards/decisions.ts`, `decideProposals` in `apiClient.ts`); evals g02-live, g07, g08, g15, `injection-note.png`, and `flow`/`then` steps in `run_eval.py`.
- **Decided (conductor, same plan):** no migration or infra (columns existed); the follow-up turn is sent once, when no link on the card is left open, with a "Check the exposure again" button for a partial decision; a company-ambiguous proposal (candidates are companies) can only be rejected, since D7 resolves parts only.
- **Problem -> fix:** none blocking. A test of mine found that the "lists all of X's suppliers" box must move to the next open link into the same company once the first is decided; it does.
- **Result:** measured locally: backend 93 passed (15 new), agents 90 passed + 1 skipped (3 new boundary tests), frontend 74 passed (10 new), `tsc`, eslint, prettier and ruff clean. The live evals (g02-live, g07, g08, g15) are **not run** (need Vertex and the local stack); assumption A3 (the two samples give exactly the two NorthRiver links) is **unverified**.
- **Slate:** §3 and §6 trust · Agentic UX; §9 Knowledge Graphs with Human-in-the-loop · Architectural Approach.

## 2026-12-18 · Claude Code · BL-009: prioritized shortlist of suppliers with no records
- **Asked:** "BL 9 next" (BR1c, C9, s09).
- **Built:** backend `services/unknowns.py` (ranking, paging, CSV), `GET /api/graph/unknowns` and `/export`, shortlist and `unknowns_total` in the exposure answer, `runway.part_runways` extracted so ranking and the runway answer share one rule; agents (tool docs, summary counts the total, prompt rule 5 and the trace-exposure skill); frontend `UnknownsSection` (grouped top 5, "Show all N", 25 per page, Export CSV); eval g17 with a `many_unknowns` fixture.
- **Decided (conductor, user said "we are running late"):** order = lowest runway, tier, single-source part, name; a supplier on several parts is ranked by its most urgent one; no runway data sorts last; a vehicle with no parts sorts last; CSV cells that start with = + - @ are prefixed with a quote (the spec's open security check).
- **Result:** measured locally: backend 102 passed (9 new), agents 91 passed + 1 skipped, frontend 81 passed (7 new), lint and types clean. Live (real Gemini, 3 runs): g01 3/3 unchanged, g17 3/3 (42 suppliers, 5 named, total stated). Not verified: deployed app, p95 of the 20 s target on a 2,000-supplier pack with the agent (only the backend part, under 3 s).
- **Slate:** §9 Knowledge Graphs · Architectural Approach; §6 Agentic UX.

## 2026-12-18 14:40 · Claude Code · BL-006: AI Activity (model-call records, routing screen)
- **Asked:** "Continue with BL-006".
- **Built:** `model_calls` table (migration 0005, `ag_common.models.ModelCall`); `POST` and `GET /api/activity` (`routes/activity.py`, `services/activity.py`, `schemas/activity.py`), demo reset clears it; agents `services/activity.py` (a per-turn recorder in a context variable, pricing from `Settings.model_prices`, one batch before `done`, 2 s cap, never fails a turn) wired into the ADK callback, doc extraction, clauses and notices, the thought plan and the suggestion; `BackendClient.post_activity`; `ActivityPanel` and an "AI Activity" button in the chat; eval g16 (`after_activity` in `run_eval.py`).
- **Decided (conductor, user away from the details, "we are running late"):** records are written by the agents service to the backend (as the architecture says), not read from logs; the baseline is the same tokens at STRONG_MODEL, an unpriced model counts 0 for both; demo reset deletes the records (architecture row), no archive; time total is the calls' times added up (parallel calls count each); the screen is per chat, not global. Review these.
- **Problem -> fix:** an unpriced model first counted only the baseline, which would inflate the saving; both are now 0 (tested).
- **Result:** measured locally: backend 101 passed (8 new), agents 101 passed + 1 skipped (11 new), frontend 81 passed (7 new), lint clean. g16 live, 3 runs x 3: saving 79-86% (estimate, target 40%); routing matched BR10 in 8 of 12 runs; every miss was the handwritten sample read as typed by the triage (Flash), a weakness of the triage, not of the recorder. Not run: the panel on a deployed app. First text on a document turn: p50 5.2-5.9 s against the 5 s target (measured).
- **Slate:** §9 Model Routing · Architectural Approach; §6 trust · Agentic UX.

## 2026-12-18 · Claude Code · BL-010: say when the site isn't in the map
- **Asked:** continue with the next backlog item (BR1d, s10).
- **Built:** backend `site.match` and `site.candidates` (`graph._resolve_site`, `_nearest` shared with vehicles); agent prompt rule 5 and the trace-exposure skill lead with the match sentence; card badge "Site not in map" / "Matched to <name>" with the names; evals g18 and g19.
- **Decided (conductor, "we are running late"):** kept the 0.3 similarity cut-off, so which sites match is unchanged; the change is that a similar match is now said out loud, with the other close names. Raising the cut-off would change verdicts, which the spec forbids. Review whether 0.3 is too loose.
- **Problem -> fix:** the `after_approval` eval fixture set `upstream_known` on two suppliers and never restored it, so g01 and g18 failed after g02 in one run (an existing bug, found now because the cases first ran together). The fixture now snapshots and restores it.
- **Result:** measured locally: backend 116 passed (6 new), agents 102 passed + 1 skipped, frontend 94 passed (6 new), lint and types clean. Live (real Gemini, 3 runs): g01, g02, g17, g18, g19 all 3/3. First text had two 8.8-8.9 s turns (p95 8.8 s vs the 5 s target) on cases that normally take 2-4 s; not investigated. Not verified: deployed app.
- **Slate:** §9 Knowledge Graphs · Architectural Approach; §6 Agentic UX.

## 2026-12-18 · Claude Code · BL-008: demo runbook and prep script (partial)
- **Asked:** "Implement this" (the part of BL-008 that needs no person on the deployed app).
- **Built:** `codebase/scripts/demo_prep.py` (stdlib: `warm`, `reset`, `check`); `codebase/docs/demo-runbook.md` (paste-ready prompts, fallback, warm-up and reset steps); slate-brief §10 scenario and moments.
- **Decided:** `check` requires verdict cannot_rule_out, no path and at least one supplier with no upstream records, because an unknown site also answers cannot_rule_out; the site name is an argument (ADR 018).
- **Problem -> fix:** login answers 204, not 200 (fixed). The repo's typed and handwritten samples are different suppliers' documents, so criterion 3 (same links) was not met. Fix, per the no-hardcoding rule: a typed copy of the handwritten note and the concrete demo script live in the client pack outside the repo (`demo/`), and the repo runbook has no company names. The typed copy is not yet run through the agent.
- **Result:** run locally only: warm, reset and check work against the local stack; the post-demo flip to "not ready" was not exercised. Not done: deployed run, recording, rehearsals (need a person on the dev URL), so BL-008 stays Ready.
- **Slate:** §10 Live Demonstration · Agentic UX, Overall Presentation.

## 2026-12-18 · Claude Code · BL-011: attach several documents to one message
- **Asked:** continue with the next backlog item (s11).
- **Built:** frontend composer holds a list of up to 5 attachments (`store.ts`, `attachDocument.ts`, `Composer.tsx`, `useChatStream.ts`): a chip and remove button each, several files at once, a sixth refused naming the limit, a rejected file named with the server's message, the same file twice shown once, Send waits for every upload; agents: `turn_document_ids` in state, prompt and read-tracing-document skill say one `doc_extract_links` call per document in the same step, `DOC_CONCURRENCY` (3) caps documents read at once; evals g20, g21 (`uploads` and `expect.docs` in `run_eval.py`).
- **Decided (conductor, "we are running late"):** one tool call per document (ADK runs them in parallel), not a list-taking tool, so each document keeps its own card, error and routing; cards show in the order they finish; no per-turn cost cap beyond max 5 documents and the existing MAX_LLM_CALLS (extraction model calls are not counted by it).
- **Problem -> fix:** g20 failed on the grader (part names read from a removed seed file); applied the parked grader fix (`PACK_DIR`, question counting).
- **Result:** measured locally: frontend 94 passed, agents 103 passed + 1 skipped, lint and types clean. Live (3 runs): g20 3/3, g21 3/3, g04 3/3, g05 3/3, g07 3/3. g20 full answer p95 17.4 s; first text p95 16 s on these multi-document turns (target 5 s, not met). Not verified: 3 typed-only documents' per-page latency (AC7), deployed app.
- **Slate:** §9 Multimodal Agents · Architectural Approach; §6 Agentic UX.
## 2026-12-18 · Claude Code · BL-012: neutral avatar in the header
- **Asked:** continue with the next backlog item.
- **Built:** `Avatar` shows the `person` icon and no letters; the accessible label and tooltip stay "Signed in anonymously"; removed `userInitials` (`components/ui/Avatar.tsx`, `app/AppLayout.tsx`, `lib/userId.ts`, `test/avatar.test.tsx`).
- **Decided:** a neutral icon, not a made-up name (the user's decision in the spec); the anonymous id is unchanged, so chat sessions still list as before.
- **Result:** measured locally: frontend 90 passed (2 new), types, lint and prettier clean. Not verified: a screenshot, or the deployed app.
- **Slate:** §6 Agentic UX (trust).

