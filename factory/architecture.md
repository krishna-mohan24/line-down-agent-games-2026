---
status: approved         # draft | approved. /build refuses to start until the user approves.
approved_by: user
approved_on: 2026-12-18
---

# Architecture: Blast Radius

Every section points to its decision records in `factory/adr/`. Product truth is `factory/product.md` v1.0 (approved).
Builds on the platform in `codebase/` (deployed and verified 2026-12-17).

## System context (C4 level 1)
```mermaid
flowchart LR
  mgr([Duty manager / purchasing manager]) -->|chat, uploads, approvals| br[Blast Radius]
  br -->|Gemini Flash-Lite / Flash / Pro| vx[(Vertex AI)]
  erp[(Client ERP extract:\non hand, in transit, build rate)] -.seeded.-> br
  docs[(Supplier tracing documents\ntyped / handwritten)] -->|upload| br
  terms[(Standard purchase terms)] -.seeded.-> br
```
ERP and terms are seeded sample data behind adapters (ADR 005). Nothing leaves the system: no send path (C1).

## Containers (C4 level 2)
```mermaid
flowchart LR
  ui[frontend/ React + Vite\nGCS + HTTPS LB] -->|SSE /agents/chat/stream| ag[agents/ ADK on Cloud Run\nag-agents, min 0 max 3]
  ui -->|REST /api/*: upload, decisions,\nactivity, page images| api[backend/api FastAPI\nag-backend, min 0 max 3]
  ag -->|REST + Bearer: tools| api
  ag -->|model calls| vx[(Vertex AI Gemini)]
  ag --> adb[(Cloud SQL: agents DB\nADK sessions)]
  api --> db[(Cloud SQL: app DB\ngraph, ERP, staging, clauses+pgvector,\nnotices, model_calls)]
  api --> gcs[(GCS documents bucket\nprivate, backend-owned)]
  api -->|embeddings| vx
```
All `/api/*` and `/agents/*` routes stay behind the access gate (ADR 011). The backend is the only owner of
the `app` schema (Alembic) and of document bytes. The agents service holds no domain state (ADR 008, 011).

## Agent graph
One orchestrator with tools (ADR 002). Model choices inside tools are routed and logged (ADR 004).
```mermaid
flowchart TD
  start([user message ± document_ids]) --> orch[orchestrator: blast_radius\nAGENT_MODEL Flash]
  orch -->|first use| skill[load_skill name]
  orch --> trace[graph_trace_exposure\nbackend rule: recursive CTE]
  orch --> run[erp_runway\nbackend rule: BR5, BR6]
  orch --> ext[doc_extract_links]
  ext --> tri[triage per page\nLIGHT_MODEL Flash-Lite]
  tri -->|typed| fx[extract: Flash]
  tri -->|handwritten / triage failed| px[extract: STRONG_MODEL Pro]
  fx --> val{validate: schema,\nentity resolution, confidence}
  val -->|fail| px
  px --> val2{validate}
  val --> prop[store proposals\nproposed / needs_clarification]
  val2 --> prop
  orch --> obl[contract_obligations\nclauses by topic + pgvector → Pro\n→ verbatim-quote check]
  orch --> note[notice_draft\nFlash → draft row]
  trace & run & prop & obl & note --> card[[card events]]
  orch --> ans([streamed answer + cards + sources])
```
**Approval is not in the graph.** A person approves through `POST /api/proposals/decisions`; the next turn reads the
confirmed graph. Approvals are rows in Cloud SQL, so they survive restarts and scale-out (agent-patterns: never in-memory).

### State schema (ADK session state, `agents` DB)
| Field | Type | Written by | Notes |
|---|---|---|---|
| `title`, `turns`, `history`, `question` | existing | chat endpoint | unchanged |
| `skills_loaded` | list[str] | `load_skill` | avoids reloading a skill within a session |
| `focus` | {site_id, vehicle_id} \| null | `graph_trace_exposure` | lets "ask again" resolve "it" / "the pickup" |
| `document_ids` | list[uuid] | chat endpoint (from the request) | documents attached in this session |
| `pending_proposal_ids` | list[uuid] | `doc_extract_links` | open proposals; the agent re-checks status via the backend, never trusts state |
| `model_calls` | list[record] (per turn, temp) | model callbacks, tools | flushed in one batch to `POST /api/activity` at `done` |

### Contract between agents/ and backend/
The pattern, unchanged in shape: the agents service runs a turn and streams; the backend owns data.
```python
# agents/: POST /agents/chat/stream — run one turn
ChatRequest(agent_id="blast_radius", session_id, user_id, message, document_ids: list[str] = [])  # new optional field
# "resume" after approval = the UI posts decisions to the backend, then sends the next chat turn;
# the turn reads confirmed state from the backend. No paused graph to resume.

# agents/ → backend/ (BackendClient, Bearer token, 10 s timeout, 2 retries on 5xx/429 for idempotent calls)
async def trace_exposure(site: str, vehicle: str | None, max_depth: int = 6) -> ExposureResult
async def runway(vehicle_id: str, line: str | None) -> RunwayResult
async def get_document_page(document_id: str, page_no: int) -> bytes
async def resolve_entities(names: list[str], kind: str) -> list[Resolution]
async def save_proposals(document_id: str, items: list[ProposalIn]) -> list[Proposal]
async def find_clauses(topics: list[str], query: str | None) -> list[Clause]
async def save_notice(draft: NoticeIn, idempotency_key: str) -> Notice
async def record_activity(session_id: str, calls: list[ModelCall]) -> None   # fire-and-forget, never fails a turn
```

## API contract
Change `codebase/docs/api-contracts.md` first, then both sides (ADR 015). All routes behind the access gate.
Efficiency rules: one round trip per tool, batch writes, conditional (idempotent) updates, cursor pagination on lists,
responses trimmed to what the caller renders (ADR 009).

| Method | Path | Purpose | Caller | Story |
|---|---|---|---|---|
| POST | /api/graph/exposure | `{site, vehicle?, max_depth≤6}` → `{verdict, paths[], unknowns[], revenue_weekly_usd}` in one query | agents | s01 |
| GET | /api/erp/runway?vehicle_id=&line= | per-part `{on_hand, in_transit_due, daily_usage, days}` + line runway + revenue counted once + `excludes: "supplier-held stock"` | agents | s04 |
| GET | /api/entities/resolve?kind=&q= (repeatable q) | trigram candidates per name `[{name, matches:[{id, name, score}]}]` | agents | s02, s03 |
| POST | /api/documents | multipart upload (≤ 10 MB, ≤ 5 pages, PNG/JPEG/PDF) → `{id, page_count, deduplicated}`; sha256 dedupe | UI | s02 |
| GET | /api/documents/{id}/pages/{n} | page image bytes (PNG), `Cache-Control: private, max-age=3600` | UI, agents | s02 |
| POST | /api/documents/{id}/proposals | batch insert extracted proposals (agent) | agents | s02 |
| GET | /api/documents/{id}/proposals | proposals with evidence and candidates | UI | s02, s03 |
| POST | /api/proposals/decisions | `{decided_by, items:[{proposal_id, decision: approve\|reject, resolution?: {part_id}, upstream_complete?}]}` (1–50), one transaction; conditional update; approved → `edges` insert (+ `upstream_known` only when ticked); per-item result (`already_decided`, `needs_resolution`, …), built in BL-005 (resolution is `part_id` only, plan D7) | UI | s03 |
| GET | /api/contracts/clauses?topics=&q=&top_k=&min_score= | topic lookup, then pgvector fallback; empty = "no clause covers this" | agents | s05 |
| POST | /api/notices | create draft (`idempotency_key` unique) | agents | s05 |
| POST | /api/notices/{id}/approve | mark approved (no send) | UI | s05 |
| POST | /api/activity | batch of model-call records for one turn | agents | s06 |
| GET | /api/activity?session_id=&cursor=&limit= | calls + totals `{cost_usd, baseline_cost_usd, saving_pct, latency_ms}` | UI | s06 |
| POST | /api/ingest/graph, /api/ingest/erp, /api/ingest/terms | domain data in (ADR 018) | operator | BL-001 |
| POST | /api/admin/demo-reset | restore the demo's starting state (deletes document-sourced edges, proposals, notices, activity) | operator | BL-008 |

**Stream events** (to the UI). The existing events stay; one is added (ADR 009).
| Event | Payload | Shown as |
|---|---|---|
| `session`, `thought`, `step`, `text`, `sources`, `suggestion`, `done`, `error` | unchanged | existing |
| `card` | `{"id", "kind", "data"}`; `kind` ∈ `exposure`, `runway`, `link_proposals`, `obligations`, `notice_draft`; `data` = the tool result, verbatim | the card renderer for that kind, inline in the answer |

Card data is the tool result, never model text: verdicts, numbers, quotes and evidence on screen are authoritative even
if the model's prose drifts (C5, F6).

## UI components
| Screen or component | Story | Generated UI? |
|---|---|---|
| `Composer` attach button → `POST /api/documents`, sends `document_ids` with the next message | s02 | no |
| `ExposureCard`: verdict badge (exposed / can't rule it out / not exposed), path chains with evidence links, unknown suppliers | s01 | no |
| `RunwayCard`: days per part and for the line, inputs table, "excludes supplier-held stock", revenue counted once | s04 | no |
| `LinkProposalsCard`: page image with evidence box (or quoted snippet: cut #1), approve / reject per link and approve all, clarification chips with candidates | s02, s03 | no |
| `ObligationsCard`: obligation → quoted clause with clause number | s05 | no |
| `NoticeDraftCard`: draft text, "draft: needs approval", Approve button, no Send | s05 | no |
| `ActivityPanel` (collapsible, right side of chat): calls with model, reason, tokens, time, cost; totals vs all-Pro | s06 | no |

## Data model
`app` database, Alembic migrations `0002_domain` and `0003_contracts_activity` (ADR 008). One client per Google Cloud
project, so there's no tenant column.
```mermaid
erDiagram
  NODES ||--o{ EDGES : "src / dst"
  NODES ||--o{ INVENTORY : part
  NODES ||--o{ SHIPMENTS : part
  NODES ||--o{ PRODUCTION_PLANS : vehicle
  NODES }o--o| CONTRACTS : "governed by"
  CONTRACTS ||--o{ CONTRACT_CLAUSES : has
  DOCUMENTS ||--o{ LINK_PROPOSALS : yields
  LINK_PROPOSALS |o--o| EDGES : "approved into"
  NODES ||--o{ NOTICE_DRAFTS : supplier
  NODES {
    uuid id PK
    text kind "site|company|part|vehicle"
    text external_ref "ERP id / DUNS"
    text name "GIN trigram"
    bool upstream_known "companies: sources documented?"
    uuid terms_contract_id FK
    jsonb attrs
  }
  EDGES {
    uuid id PK
    uuid src_id FK "upstream"
    uuid dst_id FK "downstream"
    text kind "supplies|supplies_part|used_in"
    text material
    numeric qty "used_in: per vehicle"
    text source "erp|seed|document"
    text source_ref "ERP/BOM record; ADR 017"
    uuid proposal_id FK "unique, provenance"
    text confirmed_by
    timestamptz confirmed_at
  }
  DOCUMENTS {
    uuid id PK
    uuid company_id FK
    text gcs_uri
    char sha256 "unique"
    text mime
    int page_count
    text uploaded_by
  }
  LINK_PROPOSALS {
    uuid id PK
    uuid document_id FK
    int page_no
    text kind
    text src_raw
    text dst_raw
    text part_raw
    uuid src_id FK
    uuid dst_id FK
    text status "proposed|needs_clarification|approved|rejected"
    jsonb candidates
    text evidence_quote
    jsonb evidence_box "normalized 0-1000"
    real confidence
    text extracted_by_model
    text decided_by
    timestamptz decided_at
  }
  INVENTORY {
    uuid part_id PK
    text location PK
    int on_hand_qty
    timestamptz as_of
  }
  SHIPMENTS {
    uuid id PK
    uuid part_id FK
    int qty
    date eta
    text status
  }
  PRODUCTION_PLANS {
    uuid vehicle_id PK
    text line PK
    int daily_build_rate
    numeric weekly_revenue_usd
  }
  CONTRACTS {
    uuid id PK
    text title
    text version
    date effective_date
  }
  CONTRACT_CLAUSES {
    uuid id PK
    uuid contract_id FK
    text clause_no "unique per contract"
    text heading
    text body
    text_array topics "GIN"
    vector embedding "768, HNSW"
  }
  NOTICE_DRAFTS {
    uuid id PK
    text session_id
    uuid supplier_id FK
    text body
    uuid_array clause_ids
    text status "draft|approved"
    text idempotency_key "unique"
  }
  MODEL_CALLS {
    uuid id PK
    text session_id
    text message_id
    text purpose "orchestrate|triage|extract|clauses|notice"
    text model
    text route_reason
    bool escalated
    int input_tokens
    int output_tokens
    int latency_ms
    numeric est_cost_usd
    numeric baseline_cost_usd
  }
```
**Keys and indexes (hot paths):**
- `nodes`: unique `(kind, external_ref)`; GIN `gin_trgm_ops` on `name` (entity resolution, `pg_trgm` extension).
- `edges`: unique `(src_id, dst_id, kind, coalesce(material, ''))`; btree `(dst_id, kind)` and `(src_id, kind)` (upward and downward traversal); unique `proposal_id`.
- `link_proposals`: `(document_id, status)`. `documents`: unique `sha256`.
- `inventory` PK `(part_id, location)`; `shipments (part_id, eta)`; `production_plans` PK `(vehicle_id, line)`.
- `contract_clauses`: unique `(contract_id, clause_no)`; GIN `topics`; HNSW `embedding vector_cosine_ops`.
- `model_calls (session_id, created_at)`; `notice_drafts` unique `idempotency_key`.

**Exposure query** (upward from a vehicle, bounded by its bill of materials; same shape downward from a site):
```sql
WITH RECURSIVE up(node_id, path, depth) AS (
  SELECT e.src_id, ARRAY[e.dst_id, e.src_id], 1
  FROM edges e WHERE e.dst_id = :vehicle_id AND e.kind = 'used_in'
  UNION ALL
  SELECT e.src_id, up.path || e.src_id, up.depth + 1
  FROM edges e JOIN up ON e.dst_id = up.node_id
  WHERE up.depth < :max_depth AND e.src_id <> ALL(up.path)      -- depth cap + cycle check
)
SELECT path FROM up WHERE node_id = :site_id;                    -- paths → verdict "exposed"
-- else: any node in up with kind='company' AND upstream_known = false → "can't rule it out"; else "not exposed"
```

## Scalability
| Concern | Design | Limit and next step |
|---|---|---|
| Request load | Default sizing (ADR 016): stateless Cloud Run services, min 0 / max 3, concurrency 20 (agents, long SSE turns) / 40 (backend) → ~60 concurrent chat turns; cold start after idle | Raise max instances and set min 1 (ADR 014 option); then the Vertex AI requests-per-minute quota |
| DB connections | Default `db-f1-micro` (~25, shared core) and default pools (ADR 016). Enough for the demo; under load the backend's pools (3 × 10) can exceed it. **Known limit, not claimed as scalable** | `db-custom-1-3840` + a connection budget (ADR 014's option), then Cloud SQL managed connection pooling |
| Graph size | Indexed recursive CTE, depth ≤ 6, bounded by one vehicle's BOM; measured on a synthetic ~100k-edge graph (t61) | Closure table / materialized supply tree per vehicle, refreshed on approval, if p95 > 300 ms |
| Documents | Pages extracted in parallel (concurrency 4) inside the turn; 5-page cap | Signed-URL upload + Pub/Sub-triggered Cloud Run job for batches (ADR 009) |
| Clients | One deployment per client project (data stays in the client's project, §10) | Terraform is per project already; no shared multi-tenant store needed |

## Failure handling (product §8)
| Failure | Handling | Component |
|---|---|---|
| F1 model slow/down | retries (429/5xx, backoff), 90 s turn timeout → `error` event `retryable`; demo switches to recording after 10 s | agents |
| F2 handwriting misread | evidence box/quote beside each link; reject; typed-document fallback | LinkProposalsCard |
| F3 unclear part | resolution ≠ exactly one match → `needs_clarification` + candidates | backend resolve + agents validate |
| F4 missing ERP data | runway returns `days: null, missing: [...]` per part; no estimate | backend runway |
| F5 no clause | empty clause search → "no clause covers this" | backend clauses + tool |
| F6 false "not exposed" | verdict computed by the rule; card shows it | backend graph |
| F7 notice to wrong supplier | `notice_draft` only accepts suppliers on a confirmed path (re-checked in the tool) | agents tool |
| F8 bad upload | MIME sniff, size/page caps → `422` with accepted formats | backend documents |
| F9 routing broken | ActivityPanel totals; eval g16 | ActivityPanel, evals |

## Traceability
Every item from product.md maps to at least one decision and one component.

| product.md item | Decision(s) | Component(s) |
|---|---|---|
| s01 (must) exposure | 001, 002, 006, 008, 009 | backend `/graph/exposure`; agents `graph_trace_exposure`; `ExposureCard` |
| s02 (must) document → proposals | 004, 005, 009, 011 | backend `/documents*`; agents `doc_extract_links`; `LinkProposalsCard`, `Composer` |
| s03 (must) clarify + approve | 006, 007, 009 | backend `/proposals/decisions`, `/entities/resolve`; `LinkProposalsCard` |
| s04 (must) runway + revenue | 001, 005, 008 | backend `/erp/runway`; agents `erp_runway`; `RunwayCard` |
| s05 (must) obligations + notice | 005, 006, 007, 009 | backend `/contracts/clauses`, `/notices*`; agents `contract_obligations`, `notice_draft`; `ObligationsCard`, `NoticeDraftCard` |
| s06 (must) AI Activity | 004, 010, 013 | backend `/activity`; agents model callbacks; `ActivityPanel` |
| §6 autonomy levels | 007, 009 | no approve/send tools; REST decisions; draft-only notices |
| C1 never send | 005, 007 | no send path anywhere; `NoticeDraftCard` has no Send |
| C2 unapproved links unused | 006, 008 | `link_proposals` separate from `edges` |
| C3 no false "not exposed" | 001, 006 | rule verdict with `upstream_known` |
| C4 clause quotes | 006 | verbatim-quote check in `contract_obligations` |
| C5 numbers with inputs | 001, 009 | `RunwayCard` from tool data |
| C6 no guessing | 007 | trigram resolution → `needs_clarification` |
| C7 document injection | 007 | schema-limited extraction; no write tools |
| C8 no ERP/contract edits | 005 | read-only ERP and clause routes |
| F1–F9 | 007, 013, 016 | Failure handling table |
| §9 evals and thresholds | 012 | `agents/evals/blast_radius_cases.jsonl`, `run_eval.py --runs 3` |
| §10 latency, cost, privacy | 004, 011, 013, 016 | routing, parallel pages, private bucket; cold starts handled by warm-up |
| §11 metrics | 004, 012 | ActivityPanel totals; eval report |
| §12 demo | 016, 009 | warm-up before presenting; `/api/admin/demo-reset` |

**Gaps:** none found.
