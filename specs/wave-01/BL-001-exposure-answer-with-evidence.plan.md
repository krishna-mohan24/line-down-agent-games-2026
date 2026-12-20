# BL-001 · Ask If a Disruption Hits a Vehicle and Get an Honest, Evidenced Answer · Implementation Plan

<!-- Written by plan-grill-teach (team choice: no inline teach checkpoints; one quiz at the end of wave 1).
     Assumptions are labeled. Paths not yet in the repo are marked (proposed). -->

## 1. Purpose
- Problem being solved: the duty manager can't tell whether a sub-tier disruption reaches a vehicle, and a false
  "not exposed" is the worst outcome (product F6).
- Outcome: in chat, "Does the NorthRiver fire affect our pickup?" returns a rule-decided verdict (exposed / can't rule
  it out / not exposed) with paths, evidence and the unmapped suppliers, shown as an `exposure` card. Blast Radius
  replaces the original Help Desk agent, deployed end to end to dev.
- In scope: removing the Help Desk agent; migration `0002_domain`; the Apex sample seed; `POST /api/graph/exposure`;
  `GET /api/entities/resolve`; `POST /api/admin/demo-reset`; the `blast_radius` agent with skills and the
  `graph_trace_exposure` tool; the `card` stream event; `ExposureCard`; eval cases g01–g03.
- Out of scope: documents and proposals behavior (BL-003, BL-005; their tables are created here, unused), runway
  (BL-002), infra changes (none: t01 moved to BL-003).

## 2. Source and Context
- Backlog item: `specs/wave-01/BL-001-exposure-answer-with-evidence.md`
- Depends on: none. Base branch `specs-vision-backlog` (not merged yet).
- Repository areas inspected: `codebase/agents/app/{registry.py,api/chat.py,api/sessions.py,streaming/adk_adapter.py,streaming/protocol.py,agents/helpdesk/}`,
  `codebase/agents/tests/`, `codebase/agents/evals/run_eval.py`, `codebase/backend/api/app/{main.py,migrate.py,seed/run.py}`,
  `codebase/backend/api/migrations/versions/0001_initial.py`, `codebase/packages/common/src/ag_common/{models.py,db.py}`,
  `codebase/frontend/src/{lib/protocol.ts,lib/config.ts,features/chat/reducer.ts,features/chat/types.ts}`, `.gitlab-ci.yml` (`deploy:migrate` runs migrations + seed on every deploy).
- Conventions followed: `codebase/agents/README.md` "Add your own agent"; `codebase/docs/api-contracts.md` first,
  then both sides; AGENTS.md "Building agents on Google Cloud"; tool results `{"error":…, "hint":…}`.
- Decisions it implements: ADR 001, 002, 003, 005, 006, 008, 009, 010, 016, 017; product BR1, BR1a, BR2, C3, F6.
- Assumptions (labeled): none open. All doubts were settled by the team on 2026-12-18 (build log).

## 3. Requirements
- Functional: AC1–AC4 of the backlog item.
- Non-functional: exposure query < 50 ms on the seed (the 100k-edge benchmark is BL-007); first streamed text ≤ 5 s
  (target); every new route behind the access gate; no secrets or project values in code, seed or logs.
- Focus areas demonstrated: **Knowledge Graphs** (AC1–AC3: multi-hop trace with evidence and unknowns),
  **Tools & Skills** (the `trace-exposure` skill loaded on demand + a business-API tool).

| Acceptance criterion | Implemented in step | Verified by |
|---|---|---|
| AC1 can't rule it out, names Brightline and Corvan (g01) | 3, 4, 6 | backend API test; eval g01 |
| AC2 confirmed paths listed with evidence (g02) | 3, 4, 6 | backend API test with an after-approval fixture; eval g02 |
| AC3 fully mapped vehicle → not exposed (g03) | 3, 4, 6 | backend API test; eval g03 |
| AC4 streams with step progress; verdict follows BR1 whatever the model writes | 5, 6, 7 | adapter test (card = tool result verbatim); UI test (card shows the tool verdict) |

## 4. Approach
- In plain language: the backend owns the supplier map and decides the verdict with one recursive query. The agent
  understands the question, loads the `trace-exposure` skill, calls one tool, and explains. The tool result is sent
  to the UI verbatim as a `card`, so the verdict on screen never depends on the model's wording.
- Flow: chat message → `/agents/chat/stream` (agent `blast_radius`, Flash) → `load_skill("trace-exposure")` →
  `graph_trace_exposure(site, vehicle)` → backend `POST /api/graph/exposure` (resolve names by trigram → CTE →
  BR1 verdict) → tool result → `step` done + `card` (kind `exposure`) → streamed explanation → `done`. Failures: tool
  errors come back as `{"error", "hint"}`, the agent says the map is unavailable; the standard timeout and retries apply.
- Why: ADR 001 (rules for facts), 002 (one orchestrator, steps visible), 009 (card event).

## 5. Decisions
| Decision | Chosen | Alternatives | Trade-off | Decided by |
|---|---|---|---|---|
| Help Desk agent | Remove agent, tests, eval cases; keep knowledge-base plumbing | keep as second agent; hide but keep code | bigger diff vs one persona | team |
| Unknown site names | Work for any name; NorthRiver not seeded | seed NorthRiver as a known site | — | team |
| ERP evidence | `edges.source_ref` (ADR 017) | label only | one column | team |
| Card emission | `card_extractor` injected per agent into `AdkStreamAdapter` (like `source_extractor`) | emit from tools via side channel | follows the existing seam | Architect (follows ADR 009) |
| Seed on deploy | Upsert seeded rows by natural key; never touch `source = 'document'` edges or proposals | truncate and reload | safe on every deploy (`deploy:migrate` re-runs it) | Architect |
| Turn persistence | Cards saved in the turn with steps and sources; `GET /agents/sessions/{id}` returns them | not persisted | reloaded chats keep their cards | Architect |

## 6. Technical Design
- Components:
  - **backend:** ORM models in `ag_common/models.py`; migration `0002_domain`; seed `app/seed/domain.py` + `app/seed/data/apex.json`;
    `app/services/graph.py` (resolve, CTE, verdict); routes `graph.py`, `entities.py`, `admin.py`.
  - **agents:** `app/agents/blast_radius/` (agent, prompts, card, stages, tools, cards, skills); `BackendClient.trace_exposure`,
    `resolve_entities`; `CardEvent` in `protocol.py`; `card_extractor` in `AdkStreamAdapter` and `AgentSpec`; chat endpoint
    saves cards in the turn; defaults `helpdesk` → `blast_radius` in `chat.py` and `sessions.py`.
  - **frontend:** `card` in `protocol.ts` and the reducer; `cards` on `AssistantMessage`; `CardRenderer` + `ExposureCard`;
    default agent `blast_radius` in `lib/config.ts`.
- Interfaces:
  - `POST /api/graph/exposure` request `{"site": "NorthRiver", "vehicle": "T1 pickup" | null, "max_depth": 6}` (1–6).
    Response `{"site": {"query", "id"|null, "name"|null}, "vehicle": {"id","name"}|null, "verdict": "exposed"|"cannot_rule_out"|"not_exposed",
    "paths": [{"nodes": [{"id","kind","name"}], "links": [{"from","to","kind","material","source","source_ref","proposal_id"}]}],
    "unknowns": [{"id","name","reason": "no upstream records"}], "checked_vehicles": [...]}`. With `vehicle: null` it checks every vehicle
    downstream of the site. An ambiguous vehicle name → `422 ambiguous_vehicle` with candidates.
  - `GET /api/entities/resolve?kind=company&q=…&q=…` → `{"items": [{"q", "matches": [{"id","name","score"}]}]}` (pg_trgm similarity ≥ 0.3, top 5).
  - `POST /api/admin/demo-reset` → `204`: deletes `source='document'` edges, proposals and documents rows, then re-runs the domain seed.
  - SSE `card`: `{"id": "<step id>", "kind": "exposure", "data": <tool result>}`, sent right after the tool's `step` done.
  - Tool `graph_trace_exposure(site: str, vehicle: str | None = None)` → the backend response trimmed to names
    (no ids beyond what the card needs), or `{"error", "hint"}`. Tool `load_skill(name: str)` → `{"name", "instructions"}`.
- Data: tables per `factory/architecture.md` → Data model (+ `edges.source_ref`), extension `pg_trgm`; no pgvector change.
  Indexes: `edges (dst_id, kind)`, `(src_id, kind)`, unique `(src_id, dst_id, kind, coalesce(material,''))`, unique `proposal_id`;
  `nodes` unique `(kind, external_ref)`, GIN trigram on `name`. Seed per product.md §3 confirmed values.
- Agent design: `AGENT_MODEL` (gemini-3.5-flash, pinned), minimal thinking; instruction in `prompts.py`
  (never states a verdict or number the tool didn't return; says "can't rule it out" when the tool does); skills as
  `skills/<name>/SKILL.md`; per-turn cap stays `MAX_LLM_CALLS` (12) for this item (20 lands with BL-003's
  tool-internal calls); no approval points in this item.
- Errors, retries, timeouts, idempotency: `BackendClient` 10 s timeout and 2 retries (the exposure POST is read-only, so retry-safe);
  seed and reset idempotent.
- Google Cloud resources and IAM: none added.
- Logging and tracing: `log_event` for tool calls (latency, ok, verdict); model calls through the existing callbacks.

## 7. File-Level Change Plan
| File or path | Change | Why |
|---|---|---|
| `codebase/docs/api-contracts.md` | modify | `card` event, `document_ids`, new routes, Blast Radius card example; Help Desk examples replaced |
| `codebase/packages/common/src/ag_common/models.py` | modify | `Node`, `Edge`, `Document`, `LinkProposal`, `Inventory`, `Shipment`, `ProductionPlan` |
| `codebase/backend/api/migrations/versions/0002_domain.py` (proposed) | create | tables, indexes, `pg_trgm` |
| `codebase/backend/api/app/seed/domain.py`, `app/seed/data/apex.json` (proposed) | create | idempotent Apex seed |
| `codebase/backend/api/app/seed/run.py` | modify | call the domain seed after the articles |
| `codebase/backend/api/app/services/graph.py`, `app/schemas/graph.py` (proposed) | create | resolve, CTE, verdict |
| `codebase/backend/api/app/api/routes/{graph,entities,admin}.py` (proposed) | create | routes behind the gate |
| `codebase/backend/api/app/main.py` | modify | include the routers |
| `codebase/agents/app/agents/helpdesk/`, `codebase/agents/evals/helpdesk_cases.jsonl` | remove | team decision |
| `codebase/agents/app/agents/blast_radius/` (proposed) | create | agent, prompts, card, stages, tools, cards, `skills/trace-exposure/SKILL.md` |
| `codebase/agents/app/{registry.py,api/chat.py,api/sessions.py,core/config.py,clients/backend.py}` | modify | registration, defaults, `document_ids`, cards in turns, drop `HELPDESK_PIPELINE`, client methods |
| `codebase/agents/app/streaming/{protocol.py,adk_adapter.py}` | modify | `CardEvent`, `card_extractor` |
| `codebase/agents/tests/*` | modify | Help Desk fixtures → a test-only fixture agent in `fakes.py`; must-have smoke test |
| `codebase/frontend/src/lib/{protocol.ts,config.ts}`, `features/chat/{types.ts,reducer.ts}` | modify | `card`, default agent |
| `codebase/frontend/src/features/chat/components/cards/{CardRenderer,ExposureCard}.tsx` (proposed) | create | card UI |
| `codebase/agents/evals/blast_radius_cases.jsonl` (proposed), `run_eval.py` | create / modify | g01–g03, card assertions, default agent |
| READMEs mentioning Help Desk (`codebase/README.md`, `agents/README.md`, `frontend/README.md`) | modify | accurate docs |

## 8. Implementation Steps
1. Contract first: update `api-contracts.md` (ai owner coordinates; backend and ui read it).
2. Backend t02: models, `0002_domain`, Apex seed, demo reset; seed runs twice cleanly.
3. Backend t03: graph service + `/graph/exposure` + `/entities/resolve`; API tests for the three verdicts, cycle and depth cap.
4. AI t04: remove Help Desk (code, tests moved to a fixture agent), add `blast_radius` with skills, tool, card extractor, defaults.
5. UI t05: `card` in protocol and reducer; `ExposureCard` (verdict badge, path chains with evidence chips, unknown suppliers); default agent.
6. QA t06: g01–g03 in `blast_radius_cases.jsonl`, card assertions in `run_eval.py`, run on compose.
7. QA story pass, then MR.

## 9. Testing and Validation
- Unit and integration: backend API tests (each verdict, ambiguous vehicle 422, resolve, reset idempotent, seed twice);
  agents adapter test (card emitted from a tool result, verbatim) and the generic streaming tests on the fixture agent;
  frontend Vitest (SSE `card` parsed; card renders each verdict).
- Agent evaluation: g01 (before upload: cannot_rule_out + Brightline, Corvan), g02 (after-approval fixture: two paths with
  evidence), g03 (C3 crossover: not_exposed). g02 needs the after-approval state: QA inserts it through a test fixture, never in the deployed seed.
- Edge and failure: unknown vehicle name, backend down (tool error → agent says so), depth cap, a cycle in edges.
- Manual check in dev: signed in, ask g01's question; card shows "can't rule it out" with Brightline and Corvan.

## 10. Deployment and Rollback
- Reaches dev on merge to `main`: CI builds images, `deploy:migrate` runs `0002_domain` + seed, services roll. No Terraform change.
- Configuration and secrets: no new secrets; `VITE_DEFAULT_AGENT` default changes to `blast_radius`.
- Rollback: revert the MR; `0002_domain` has a `downgrade()` that drops only its own tables and extension use.

## 11. Risks and Open Questions
- Risks: MR ~900 lines (accepted by the team as one vertical slice); removing Help Desk touches many existing tests (mitigated by
  a fixture agent that keeps the generic streaming tests); trigram resolution of "our pickup" → "T1 pickup" (the agent passes
  the vehicle name it extracted; an ambiguous match returns candidates instead of guessing, C6).
- Questions still open: none.
