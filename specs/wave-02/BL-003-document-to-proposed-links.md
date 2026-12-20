# BL-003 · Upload a Supplier Document and See the Links It Implies, With Evidence

| Field | Value |
|---|---|
| Wave | wave-02 |
| Status | Done |
| Depends on | BL-001 |
| Focus areas | Multimodal Agents, Model Routing |
| Touches | frontend · agents · backend · data |

## User Story
As a supply-chain duty manager, I want to upload a supplier's tracing document and see the supplier links it implies, each next to its evidence, so that I can fill the gaps in our map.

## Context
The start of the demo's wow (moment 2): a handwritten document becomes proposed links. The riskiest item (decisions.md D3), so test extraction on the prepared samples first. Cut #1 applies: if behind, show evidence as a quoted snippet with the page instead of a highlighted region. Source: approved product.md story s02 (factory/product.md v1.0).

## Scope
- In scope: Upload in the chat (typed, scanned or handwritten page); extraction of proposed links; evidence beside each link; routing each page per BR10, logged
- Out of scope: Approving links and the clarifying question (BL-005); the AI Activity screen (BL-006)

## Acceptance Criteria
1. **Given** a typed tracing document, **when** it's uploaded, **then** at least 90% of the expected links are proposed (from → to, material/part), each next to its evidence, with 0 invented companies (g04).
2. **Given** the handwritten tracing document, **when** it's uploaded, **then** at least 80% of the expected links are proposed with their evidence and 0 invented companies (g05).
3. **Given** extraction finishes, **then** the links are marked "proposed" and no answer uses them yet.
4. **Given** a blank, unreadable or unsupported file, **when** it's uploaded, **then** the agent says what it couldn't read or which formats work, and proposes nothing (g06, F8).
5. **Given** a typed page and a handwritten page, **when** each is processed, **then** the typed page goes to the fast model and the handwritten page to the strong model, and each call is logged with model, reason, time and estimated cost (BR10).

## Definition of Done
- [ ] Every acceptance criterion passes, with an automated test where practical
- [ ] Deployed to the dev environment with the repo's Terraform and pipeline, and checked there
- [ ] Follows "Building agents on Google Cloud" in AGENTS.md where it applies (secrets, service accounts, logging)
- [ ] `specs/build-log.md` has an entry and `specs/slate-brief.md` is current
- [ ] Merged to `main`

## Architecture Decisions
Accepted 2026-12-18 (decided by the team; records in `factory/adr/`, design in `factory/architecture.md`).
- Includes t01 (moved here by the user, 2026-12-18): private documents bucket + backend IAM, and `STRONG_MODEL`, whose pinned Gemini Pro ID is read from the project's Model Garden when this item is planned (public docs list only `gemini-3-pro-preview`)
- Upload: `POST /api/documents` multipart (≤ 10 MB, ≤ 5 pages, PNG/JPEG/PDF), sha256 dedupe, private bucket owned by the backend; agents read page images through the backend (ADR 009, 011)
- Routing: Flash-Lite triage per page → Flash (typed) or Pro (handwritten); failed validation → one escalation to Pro; every call logged with reason and cost (ADR 004)
- Unresolved parts or companies (trigram) → `needs_clarification` with candidates; output schema-limited to link fields (ADR 007)
- Pages extracted in parallel (4) inside the chat turn; scale path is signed-URL upload + Pub/Sub job (ADR 009, 013)
- MR expected ~700 lines; kept as one vertical slice (confirmed by the team)

## Plan
Tasks from `factory/plan.md`. The `plan-grill-teach` step refines them into `BL-003-document-to-proposed-links.plan.md`.

| ID | Story | Owner | Task | Acceptance test | Depends on | Parallel |
|---|---|---|---|---|---|---|
| t01 | s02 (BL-003) | devops | Private documents bucket + backend `objectAdmin` on it; `models.strong` → `STRONG_MODEL` (pinned Gemini Pro ID from Model Garden) | `terraform fmt/validate`, `policy_check` 0 errors; plan shows only the bucket, IAM binding and env var | — | yes |
| t11 | s02 | backend | `POST /api/documents` (multipart, MIME sniff, 10 MB / 5 pages, sha256 dedupe, PDF → PNG pages, GCS), `GET …/pages/{n}`, `POST/GET …/proposals` | API tests: caps → 422 (F8), dedupe returns same id, page bytes served | t01, t02 | yes |
| t12 | s02 | ai | `doc_extract_links`: Flash-Lite triage → Flash or Pro → validate (schema, entity resolution, confidence) → one escalation to Pro; pages in parallel (4); model-call records; `read-tracing-document` skill | unit tests with recorded model responses: typed → Flash, handwritten → Pro, failed validation → escalated; unresolved part → `needs_clarification` | t03, t11 | no |
| t13 | s02 | ui | `Composer` attach + upload client; `LinkProposalsCard` read-only (page image + evidence box, or quote: cut #1; statuses) | Vitest: upload flow with mocked API; card renders proposals fixture | t05, t11 | yes |
| t14 | s02 | qa | Sample documents (typed, handwritten, unclear part) with expected links; g04–g06 | extraction ≥ 90% typed, ≥ 80% handwritten, 0 invented companies (measured) | t12, t13 | no |

## Notes and Open Questions
- How routing decides is settled in `/architect`; this item only has to follow BR10's policy and log it.
- Sample documents (typed, handwritten, unclear part number) must exist before this item starts.
