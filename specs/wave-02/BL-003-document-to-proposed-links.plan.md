# Plan · BL-003 · Upload a Supplier Document and See the Links It Implies, With Evidence

Written 2026-12-18 by the conductor (FantasticSeven /build). The user was away and asked for the wave to be built with the
recommended option for every open question; each one is marked **(recommended, to review)** and listed in the user's
local review file.

## 1. Goal
A manager attaches a supplier's tracing document (typed, scanned or handwritten) in the chat; the agent proposes the
supplier links it implies, each next to its evidence, routing each page to the cheapest model that can read it.
Nothing proposed is used by any answer until a person approves it (BL-005).

## 2. Acceptance criteria (from the backlog item)
AC1 typed ≥ 90% of expected links, 0 invented companies (g04) · AC2 handwritten ≥ 80%, 0 invented (g05) · AC3 links are
"proposed", unused by answers · AC4 blank/unreadable/unsupported → says what it couldn't read, proposes nothing (g06, F8)
· AC5 typed page → Flash, handwritten → Pro, each call logged with model, reason, time and estimated cost (BR10).

## 3. Starting point
BL-001/BL-002 code: `documents` and `link_proposals` tables already exist (`0002_domain`), the `card` event, the
`blast_radius` agent with skills, `document_ids` on the chat request (stored in session state). No bucket, no upload.

## 4. Critique
- Riskiest item of the product (D3): extraction quality on handwriting. QA prepares the sample documents first.
- Model logging: `model_calls` and `POST /api/activity` belong to BL-006. Pulling them in here would make this MR larger
  than the ~700 lines agreed. AC5 says "logged": a structured log entry per call (Cloud Logging) plus the model on each
  proposal (`extracted_by_model`, existing column) and the route and reason per page in the card satisfies it; BL-006 adds persistence. **(recommended, to review)**
- The Pro model: public docs list only `gemini-3-pro-preview`; a read-only probe of this project (2026-12-18) found
  that `gemini-3.5-pro`, `gemini-3-pro`, `gemini-3-pro-preview`, `gemini-2.5-pro` and `gemini-3.1-pro` return 404,
  and `gemini-3.1-pro-preview` answers. `STRONG_MODEL = gemini-3.1-pro-preview` (pinned; a preview model, so its
  behaviour may change before GA). **(recommended, to review)**
- The handwritten sample: no real handwritten scan exists in the repo. QA renders one with a handwriting-style font and
  slight rotation/noise; a real handwritten scan should replace it before the demo. **(recommended, to review)**

## 5. Decisions
| Decision | Chosen | Alternatives | Decided by |
|---|---|---|---|
| Upload path | Multipart to the backend, synchronous page extraction in the chat turn | signed URL + job | ADR 009 (team) |
| Storage | Private GCS bucket `<prefix>-documents`, uniform access, no public access, backend SA `roles/storage.objectAdmin` on the bucket only; local compose uses a directory volume | backend DB bytes | ADR 011 (team) |
| Page format | PNG pages (PDF rendered with `pypdfium2`, 150 dpi); images passed through after re-encoding | send PDF to the model | conductor **(recommended, to review)** |
| Routing | Flash-Lite triage per page → `typed` → Flash, `handwritten`/`low_quality` → Pro; failed validation → one retry on Pro | always Pro | ADR 004 (team) |
| Validation | JSON schema limited to link fields; parts must resolve by trigram against `nodes` (≥ 0.3), else `needs_clarification` with candidates; a company that matches a node gets its id, a company that matches none stays `proposed` as a **new** company (`src_id`/`dst_id` null, raw name kept) if its name appears in the evidence quote, and is dropped otherwise (0 invented companies) | trust the model | ADR 007 (team) |
| Model-call log | Structured log per call (model, reason, latency, tokens, est. cost) + `extracted_by_model` on proposals; route and reason per page in the card | `model_calls` table now | conductor **(recommended, to review)** |
| Strong model | `gemini-3.1-pro-preview` | wait for a GA Pro | conductor **(recommended, to review)** |
| Proposal fields | Migration `0003_proposal_fields`: `link_proposals.material text`, `part_id uuid` (FK nodes), `created_at`; `documents.filename`, `created_at` | material in `part_raw` | conductor **(recommended, to review)** |
| Unknown companies | A company named in the document but not in `nodes` (e.g. NorthRiver Aluminum) is proposed with `src_id: null` and `src_raw` kept; BL-005 creates it on approval as a `site` node | create nodes now | conductor, from BL-001's note **(recommended, to review)** |

## 6. Technical design
- **Infra (t01):** `google_storage_bucket.documents` (private, uniform, `public_access_prevention = "enforced"`,
  no timed delete, versioning, 90-day soft delete, `force_destroy = false`, labels), `google_storage_bucket_iam_member` backend SA `roles/storage.objectAdmin`; `models.strong`
  → env `STRONG_MODEL` on the agents service; env `DOCUMENTS_BUCKET` on the backend. `fmt`, `validate`,
  `policy_check` 0 errors. Applied only by CI on merge.
- **Backend (t11):** `POST /api/documents` (multipart; sniff magic bytes; PNG/JPEG/PDF; ≤ 10 MB; ≤ 5 pages; sha256
  dedupe returns the existing id with `deduplicated: true`; 422 `unsupported_file` / `too_large` / `too_many_pages` with
  a message naming what works), `GET /api/documents/{id}` (meta), `GET /api/documents/{id}/pages/{n}` (PNG),
  `POST /api/documents/{id}/proposals` (agent batch insert, 1–50, idempotent per document: replaces the document's
  still-`proposed` rows), `GET /api/documents/{id}/proposals`. Storage behind a small interface: GCS in the cloud, a
  local directory in compose. All behind the access gate.
- **Agents (t12):** tool `doc_extract_links(document_id)` → fetch meta and page PNGs from the backend; per page in
  parallel (max 4): triage on `LIGHT_MODEL` (`typed | handwritten | low_quality | blank`), extract on `AGENT_MODEL` or
  `STRONG_MODEL` with a response schema; validate; on failure one retry on `STRONG_MODEL`; resolve names with
  `GET /api/entities/resolve`; post proposals; return `{document_id, pages: [{n, route, model, reason, latency_ms,
  est_cost_usd}], proposals: [...], unreadable_pages: [...]}` → card kind `link_proposals`. Skill
  `read-tracing-document`. The prompt: when `document_ids` is set and the user asks about the document, call the tool;
  proposals are never used as confirmed links.
- **UI (t13):** attach button in the `Composer` (PNG/JPEG/PDF, ≤ 10 MB, client-side check), upload with progress, chip
  of the attached file, `document_ids` in the next chat request; `LinkProposalsCard`: per proposal from → to, material
  or part, status badge "Proposed" / "Needs clarification", the page image with the evidence box drawn (or the quote:
  cut #1), model and route per page.

## 7. File-level change plan
| Path | Change |
|---|---|
| `codebase/infra/{storage_documents.tf,variables.tf,cloud_run_backend.tf,cloud_run_agents.tf}` | bucket, IAM, env vars |
| `codebase/compose.yaml`, `.env.example` files | local documents volume, `STRONG_MODEL` |
| `codebase/backend/api/app/{services/documents.py,services/storage.py,api/routes/documents.py,schemas/documents.py}` | upload, pages, proposals |
| `codebase/agents/app/agents/blast_radius/{doc_extract.py,tools.py,cards.py,card.py,prompts.py}`, `skills/read-tracing-document/SKILL.md` | extraction tool |
| `codebase/frontend/src/features/chat/components/{Composer.tsx,cards/LinkProposalsCard.tsx}`, `src/lib/api.ts` | upload, card |
| `codebase/agents/evals/{documents/,blast_radius_cases.jsonl}` | sample documents, g04–g06 |
| `codebase/docs/api-contracts.md` | document routes, `link_proposals` card |

## 8. Steps
t01 + t11 (devops/backend) ∥ t13 (UI against the contract) ∥ t14a (QA: sample documents + expected links) → t12 (ai) →
t14 (QA evals, 3 runs) → fix round → MR.

## 9. Testing
Backend: caps → 422, dedupe, page bytes, proposals idempotent. Agents: recorded model responses: typed → Flash,
handwritten → Pro, failed validation → escalated, unresolved part → `needs_clarification`, invented company dropped.
UI: upload flow with a mocked API; card renders the fixture. Evals: g04–g06 on the samples with the real models,
3 runs; measured recall per document and invented companies.

## 10. Deployment and rollback
Terraform adds one bucket, one IAM binding and two env vars; nothing destroyed. Rollback: revert the MR; the bucket is
empty-able and has a lifecycle rule.
