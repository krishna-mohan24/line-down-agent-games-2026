# API contracts

These are the contracts between the frontend, the agents service, the backend, and the jobs and function. Change a
contract here first, then change both sides.

Paths are the same everywhere:
- **Locally**, the Vite dev server proxies `/api` to `backend:8080` and `/agents` to `agents:8081`.
- **In the cloud**, the HTTPS load balancer routes `/api/*` to the backend, `/agents/*` to the agents service, and
  everything else to the frontend bucket.

| Service | Local port | Route prefix | Cloud Run name |
|---------|-----------|--------------|----------------|
| backend (`codebase/backend/api`) | 8080 | `/api` | `ag-backend` |
| agents (`codebase/agents`) | 8081 | `/agents` | `ag-agents` |
| embed-article function (`codebase/jobs/events/embed-article`) | 8082 | `/` | `ag-embed-article` |
| frontend (Vite dev) | 5173 | `/` | GCS bucket behind the LB |

All JSON uses **snake_case**. Timestamps are ISO-8601 UTC strings unless noted. Error bodies look like this:

```json
{"error": {"code": "not_found", "message": "Article not found", "retryable": false}}
```

---

## Authentication (shared access password)

Every route on the backend and the agents service needs a signed session token, **except** `/api/health`,
`/agents/health` and the three `/api/auth/*` routes below. This is a precaution against a leaked URL, not per-user
identity: everyone who knows the password is "in", and chats still go by the anonymous `user_id`.

- **Password:** `APP_PASSWORD`, the same value in both services. Locally `codebase/.env` (default
  `local-dev-password`); in the cloud Secret Manager `ag-app-password`, which CI fills from the Mars CI/CD variable
  `APP_PASSWORD`. If it is empty, protected routes answer `503 auth_not_configured` (fail closed).
- **Token:** `v1.<expiry epoch>.<HMAC-SHA256>`, the key derived from `APP_PASSWORD` (changing the password signs
  everyone out). Code: `app/core/auth.py` in both services (identical copies).
- **Browser:** an HttpOnly, Secure, `SameSite=Strict`, `Path=/` cookie `ag_session`, valid 7 days. `fetch` sends it on
  every same-origin call (JSON and SSE); the frontend never handles the token.
- **Server to server:** `Authorization: Bearer <token>`. The agents service mints a 5-minute token per backend call.
  A new caller (a job, a script) does the same with the shared `mint_token(APP_PASSWORD, ttl_s)`.
- **Errors:** `401 {"error": {"code": "unauthenticated", …}}` without a valid token; the frontend then shows the
  sign-in screen.

### `POST /api/auth/login`

Request `{"password": "…"}` (1–256 characters). `204` and `Set-Cookie: ag_session=…` on a match;
`401 invalid_password` (after a short delay) otherwise; `503 auth_not_configured` if no password is set.

### `POST /api/auth/logout`

`204`; expires the cookie.

### `GET /api/auth/session`

`200 {"authenticated": true}` or `{"authenticated": false}`. The frontend calls it on load to choose between the
sign-in screen and the app.

---

## Backend REST API (`/api`)

### `GET /api/health`

Returns `200 {"status": "ok", "database": "ok", "vector": "ok"}`. If either check fails it returns `503` with
`"status": "degraded"` and that field set to `"error: <reason>"`.

### `GET /api/knowledge/articles?q=&limit=50`

```json
{"items": [{"id": "uuid", "slug": "judging", "title": "How judging works", "source_url": "https://…",
            "tags": ["judging"], "chunk_count": 6, "embedded_count": 6, "updated_at": "…"}]}
```

`q` is an optional case-insensitive filter on the title. `limit` is 1–200.

### `GET /api/knowledge/articles/{id_or_slug}`

Returns the same fields as a list item plus `"body": "<markdown>"` and `"created_at"`. Returns `404` if there is no
match.

### `POST /api/knowledge/articles`

Request body (status `201`):

```json
{"slug": "optional-kebab", "title": "…", "body": "<markdown>", "source_url": null, "tags": []}
```

- The response is the article.
- The article is split into chunks, which start without embeddings.
- The event `knowledge.article.created` is published (see Events below).
- `409` if the slug already exists.

### `POST /api/knowledge/search`

```json
{"query": "How is Agentic UX scored?", "top_k": 5, "min_score": 0.6}
```

- `query`: 1–500 characters.
- `top_k`: 1–10, default 5.
- `min_score`: 0–1, default 0.6 (measured with gemini-embedding-001: on-topic 0.64–0.75, off-topic 0.49–0.54).

Response:

```json
{"query": "…", "results": [{"chunk_id": "uuid", "article_id": "uuid", "slug": "judging", "title": "How judging works",
  "source_url": "https://…", "content": "<chunk text>", "score": 0.83}]}
```

- `score = 1 - cosine_distance`, sorted from highest to lowest.
- Chunks scoring below `min_score` are dropped. **An empty `results` list means "not found"**, and callers must treat
  it that way.

### `POST /api/feedback`

```json
{"session_id": "…", "message_id": "…", "user_id": "…", "rating": 1, "comment": null}
```

- `rating` is `1` or `-1`.
- Returns `201 {"id": "uuid"}`.

### `POST /api/jobs/reindex`

```json
{"article_ids": ["uuid"]}
```

`article_ids` is optional; leave it out to reindex everything that is missing or stale. Returns `202`:

```json
{"mode": "cloudrun", "execution": "projects/…/executions/…", "message": "Reindex started"}
```

In local mode it returns `"mode": "local"` and a message that says how to run the job:
`docker compose run --rm reindex`.

### `POST /api/graph/exposure` (BL-001)

Does a disrupted site reach a vehicle through **confirmed** supplier links? The verdict is decided here by rule (product
BR1, BR1a), never by a model.

```json
{"site": "NorthRiver", "vehicle": "T1 pickup", "max_depth": 6}
```

- `site`: 1–200 characters, any name. A name that matches no site in the map means no confirmed links (BR1a).
- `vehicle`: optional; `null` checks every vehicle. `max_depth`: 1–6, default 6.

```json
{"site": {"query": "NorthRiver", "id": null, "name": null, "match": "none", "candidates": []},
 "vehicle": {"id": "uuid", "name": "T1 pickup"},
 "verdict": "cannot_rule_out",
 "paths": [{"nodes": [{"id": "uuid", "kind": "site", "name": "…"}],
            "links": [{"from": "uuid", "to": "uuid", "kind": "supplies", "material": "aluminum sheet",
                       "source": "erp", "source_ref": "ERP sourcing record SR-1042", "proposal_id": null}]}],
 "unknowns": [{"id": "uuid", "name": "Brightline Stamping", "reason": "no upstream records", "tier": 1,
               "part": "Aluminum hood", "tier1": "Brightline Stamping", "runway_days": 6.4, "single_source": true}],
 "unknowns_total": 42,
 "checked_vehicles": [{"id": "uuid", "name": "T1 pickup", "verdict": "cannot_rule_out"}]}
```

- `verdict`: `exposed` (at least one path) · `cannot_rule_out` (no path, but a company in the vehicle's supply tree has
  `upstream_known = false`) · `not_exposed`. With `vehicle: null`, the top-level verdict is the worst of `checked_vehicles`.
- `site.match` (BR1d): `exact` (a mapped site has that name, any case), `similar` (matched to `site.name` at similarity >= 0.3; `candidates` lists the other close names) or `none` (no site in the map; `id` and `name` are null and `candidates` holds up to 3 nearest names, even below the threshold, to offer and never to use). The match state never changes the verdict rule.
- Paths run from the site to the vehicle; `nodes` are in that order, `links` between consecutive nodes.
- `422 ambiguous_vehicle` when the vehicle name matches more than one vehicle, with the candidates inside the error object:
  `{"error": {"code": "ambiguous_vehicle", "message": "…", "retryable": false, "candidates": [{"id", "name"}]}}`.
  `404 vehicle_not_found` when it matches none, with up to 3 nearest vehicle names as `candidates` inside the error object
  (same shape; may be empty) so the agent can offer them. Resolution: a unique exact name (case-insensitive) wins; otherwise a single
  match, or a top score that beats the second by ≥ 0.1; trigram similarity ≥ 0.3.
- A vehicle with no parts recorded is `cannot_rule_out`, with `unknowns: [{"id": <vehicle id>, "name": <vehicle>, "reason": "no parts recorded for this vehicle"}]` (BR1b); its `tier`, `part`, `tier1`, `runway_days` and `single_source` are null and it sorts last.
- `unknowns` is a **shortlist of at most 5**, most urgent first (BL-009, BR1c); `unknowns_total` is how many suppliers have no upstream records. `unknowns` is the complete list only when its length equals `unknowns_total`. Order: lowest `runway_days` of the part it supplies first (the BR5 rule; null = no runway data, last), then `tier` (1 = supplies the part directly), then a `single_source` part, then name. A supplier that reaches the vehicle several ways is ranked by its most urgent way. The limit, the order and the page never change `verdict`.

### `GET /api/graph/unknowns?site=…&vehicle=…&offset=0&limit=25` (BL-009)

Every supplier with no upstream records, in the same order as the shortlist, one page at a time. `site` required;
`vehicle` optional (all vehicles when omitted); `limit` 1–100, default 25.

```json
{"total": 42, "offset": 0, "items": [{"id": "uuid", "name": "…", "reason": "no upstream records", "tier": 1,
 "part": "…", "tier1": "…", "runway_days": 6.4, "single_source": false}], "next_offset": 25}
```

`next_offset` is null on the last page.

### `GET /api/graph/unknowns/export?site=…&vehicle=…` (BL-009)

The full list, not only the shortlist, as `text/csv` with a `Content-Disposition: attachment` header. Columns: `name,
tier, tier_1_supplier, part, runway_days, single_source, reason` (`runway_days` is "no runway data" when unknown). A
cell that starts with `=`, `+`, `-` or `@` gets a leading `'` so a spreadsheet does not run it as a formula.

### `GET /api/entities/resolve?kind=company&q=…&q=…` (BL-001)

Fuzzy name matching (trigram similarity ≥ 0.3, top 5 per name). `kind`: `site`, `company`, `part`, `vehicle`.
For `kind=part` the query is also matched against the part number (`external_ref`, e.g. `AL-HOOD-T1`): an exact
match (case-insensitive) scores 1.0; otherwise the better of the name and part-number similarity counts. Each match
also carries `external_ref`.
`q`: 1–10 names, each 1–200 characters.

```json
{"items": [{"q": "Brightline", "matches": [{"id": "uuid", "name": "Brightline Stamping", "score": 0.71}]}]}
```

### `POST /api/admin/demo-reset` (BL-001)

`204`. Operator reset: deletes links with `source = "document"`, link proposals and document rows. It loads no data;
reload the client data pack afterwards (`scripts/load_dataset.py`). Behind the access gate like every route.

### `POST /api/ingest/graph` and `POST /api/ingest/erp` (BL-001, ADR 018)

Domain data in. Behind the access gate; the agent never calls them (product C8).

`/graph` body: `{"nodes": [{"kind", "external_ref", "name", "upstream_known?", "attrs?"}], "edges": [{"src", "dst",
"kind", "material?", "qty?", "source": "erp"|"seed", "source_ref"}]}`. `src` and `dst` are `external_ref`s. Upserts only:
never deletes, never overwrites a `document` edge. `source = "document"` is `422`.

`/erp` body: `{"production_plans": [{"vehicle", "line", "daily_build_rate", "weekly_revenue_usd"}], "inventory":
[{"part", "location", "on_hand_qty", "as_of?"}], "shipments": [{"part", "qty", "eta", "status"}]}`. Plans and inventory
upsert; the shipments sent for a part replace that part's open rows.

Both return `200 {"counts": {...}}`; an unknown `external_ref` is `422` and nothing is written.

### `POST /api/ingest/terms` (BL-004, ADR 018)

The standard purchase terms in. Behind the access gate; the agent never calls it. Load the graph first (the suppliers
must exist).

Body: `{"contract": {"title", "version", "effective_date?"}, "clauses": [{"clause_no", "heading", "topics": [...],
"body"}], "supplier_refs": ["<company external_ref>", ...]}`. `topics` must come from the fixed list (`notification`,
`recovery`, `force_majeure`, `cover`, `payment`, `warranty`, `confidentiality`, `termination`). The contract upserts on
`(title, version)` and each clause on `(contract, clause_no)`; the listed suppliers are linked to the contract. A clause
whose heading or body changed loses its embedding (the next semantic lookup embeds it again); nothing is deleted and no
embedding service is called here. Returns `200 {"counts": {"contracts", "clauses", "clauses_changed", "suppliers"}}`.
An unknown supplier ref, a ref that is not a company, or an unknown topic is `422` and nothing is written.

### `GET /api/erp/runway?vehicle=&site=&line=` (BL-002)

Production runway for the vehicle's parts that sit on a **confirmed** path from `site` (product BR5, BR6).

```json
{"vehicle": "T1 pickup", "site": "NorthRiver", "unit": "production_days",
 "parts": [{"part": "Aluminum hood", "part_ref": "AL-HOOD-T1", "on_hand": 4200, "daily_usage": 840,
            "in_transit_counted": [{"qty": 840, "eta_day": 2}], "in_transit_excluded": [{"qty": 1680, "eta_day": 9}],
            "days": 6.0, "missing": []}],
 "line": {"name": "Dearborn", "days": 6.0, "limiting_part": "Aluminum hood"},
 "revenue_weekly_usd": 210000000, "revenue_counted_once": true,
 "excludes": "supplier-held stock", "note": null}
```

- Days are **production days** (5 per week) with one decimal. A shipment counts only if it arrives before the part runs out.
- A part with no inventory, build rate or BOM quantity: `"days": null, "missing": ["on_hand" | "build_rate" | "qty_per_vehicle"]`;
  no estimate (F4). A build rate of 0 counts as missing. The line value uses the parts it can compute, and `note` names
  the parts left out.
- No confirmed path: `"parts": []`, `"line": null`, `"revenue_weekly_usd": null`, `"note": "no confirmed exposure"`.
- Without `line`, the vehicle's first production plan (by line name) is used.
- The `runway` card's `data` is this response plus a `days_text` string ("6.0") next to every non-null `days`, added by
  the agents' tool so the model quotes one decimal. Only shipments with status `in_transit` count.


---

### `POST /api/documents` (BL-003)

Multipart upload (`file` field) of one supplier document: PNG, JPEG or PDF, at most 10 MB and 5 pages. The type is
checked from the file's bytes, not its name. Stored privately (GCS in the cloud, a local directory in compose).

```json
{"id": "6f1c…", "filename": "brightline-subtier.pdf", "mime": "application/pdf", "page_count": 1, "deduplicated": false}
```

- Same bytes again (sha256) → `200` with the existing `id` and `"deduplicated": true`; new → `201`.
- `422` with `code` `unsupported_file` ("Upload a PNG, JPEG or PDF"), `too_large` (> 10 MB), `too_many_pages` (> 5) or
  `empty_file`; the `message` names what works (F8).

### `GET /api/documents/{id}` (BL-003)
`{"id", "filename", "mime", "page_count", "created_at"}`; `404 document_not_found`.

### `GET /api/documents/{id}/pages/{n}` (BL-003)
Page `n` (1-based) as `image/png` (PDF pages rendered at 150 dpi; images re-encoded as PNG),
`Cache-Control: private, max-age=3600`. `404` for an unknown document or page.

### `POST /api/documents/{id}/proposals` (BL-003, agents only)

Replaces the document's proposals that are still `proposed` or `needs_clarification` with this batch (1–50), so a
retry doesn't duplicate them. Decided proposals are never touched.

```json
{"items": [{"page_no": 1, "kind": "supplies", "src_raw": "NorthRiver Aluminum (Plant 2)", "dst_raw": "Brightline Stamping",
            "part_raw": "AL-HOOD-T1", "material": "aluminum sheet 5182-O",
            "src_id": null, "dst_id": "…", "part_id": "…",
            "status": "proposed", "candidates": [],
            "evidence_quote": "NorthRiver Aluminum, Plant 2 — aluminum sheet 5182-O — AL-HOOD-T1",
            "evidence_box": [120, 80, 180, 920], "confidence": 0.92, "extracted_by_model": "gemini-3.5-flash"}]}
```

→ `{"items": [<proposal with id>]}`. `status` is `proposed` or `needs_clarification` (then `candidates`:
`[{"id","name","kind"}]`). `src_id`/`dst_id` null = a company not yet in the map (created as a `site` node on approval, BL-005).
`evidence_box` is `[ymin, xmin, ymax, xmax]` normalized to 0–1000, or null when only the quote is known.

### `GET /api/documents/{id}/proposals` (BL-003)
`{"document_id", "items": [<proposal with id, status, decided_by, decided_at>]}`.

### `POST /api/proposals/decisions` (BL-005, UI only)

A person's approve or reject on proposed links. Only the card's buttons call it: the agents service has no tool and no
client method for it (ADR 007). Behind the access gate like every route.

```json
{"decided_by": "Dana Reyes",
 "items": [{"proposal_id": "…", "decision": "approve", "resolution": {"part_id": "…"}, "upstream_complete": false}]}
```

`decided_by` is 1–80 printable characters, **self-declared** (the app has one shared password and no user identity).
`items`: 1–50. `resolution.part_id` is needed to approve a `needs_clarification` proposal and must be one of its stored
`candidates` of kind `part`. `upstream_complete` (default false, honoured only on an approval) sets `upstream_known` on
the downstream company: "this document lists all of its suppliers" (C3). Everything runs in one transaction.

→ `200 {"items": [{"proposal_id", "result", "status", "edge_id", "created_nodes": []}], "counts": {"approved": 2}}`.
`result` is one of:

| result | meaning |
|---|---|
| `approved` | an `edges` row now exists (`source` `document`, `proposal_id`, `confirmed_by`, `confirmed_at`); `created_nodes` names any map node this approval created |
| `rejected` | the proposal is marked rejected with who and when; no edge |
| `already_decided` | the proposal was decided before; nothing changed (a repeat is safe) |
| `already_in_map` | the same link was already an edge; the proposal is marked approved, no second edge, `edge_id` is the existing one |
| `needs_resolution` | an unclear proposal approved without a choice, or one that cannot become a link as stored (a name missing, two map nodes share the name); it stays open |
| `invalid_resolution` | `part_id` is not one of the proposal's candidates; it stays open |
| `not_found` | no such proposal |

A company the document names that the map lacks becomes a `site` node named as written (`external_ref`
`DOC-<proposal id prefix>-src|dst`, `attrs.created_from_proposal`); a node with the same name (case-insensitive) is
reused. A chosen part is kept on the proposal as provenance; edges have no part column, so it does not change an
exposure verdict. `422` only for a malformed body, an empty or over-long name, or a batch outside 1–50. The demo reset
also removes the nodes an approval created once no link uses them.

**`link_proposals` card** (BL-003): the `doc_extract_links` tool result,
`{"document_id", "filename", "pages": [{"n", "route": "typed|handwritten|low_quality|blank", "model", "reason",
"latency_ms", "est_cost_usd", "escalated": false}], "items": [<proposal with id>], "unreadable_pages": [n],
"dropped": {"invented_company": 0, "invalid": 0}}`. Page images come from `GET /api/documents/{id}/pages/{n}`.

### `GET /api/contracts/clauses?topics=&q=&supplier_id=&top_k=&min_score=` (BL-004)

Clauses of the standard purchase terms that govern a supplier (`supplier_id` → `nodes.terms_contract_id`; omitted = the
only contract). `topics`: repeatable, from `notification`, `recovery`, `force_majeure`, `cover`, `payment`,
`warranty`, `confidentiality`, `termination`. Topic tags are tried first; with no `topics`, or none matching, `q`
(1–500 chars) is matched by pgvector cosine similarity (`top_k` 1–10, default 5; `min_score` 0–1, default 0.70).
An empty `items` list means **no clause covers this** (F5). Nothing here ever writes.

```json
{"contract": {"id": "uuid", "title": "Apex Motors Standard Purchase Terms", "version": "2024-01"},
 "match": "topics",
 "items": [{"clause_no": "7.2", "heading": "Notice of supply disruption", "topics": ["notification"],
            "body": "The Supplier shall notify the Buyer … ", "score": null}]}
```

- `match`: `topics` (tag lookup, `score` null) · `semantic` (`score` 0–1) · `none` (`items` empty).
- `400 invalid_topic` for a topic outside the list; `422` when neither `topics` nor `q` is given.

### `POST /api/notices` (BL-004, agents only)

Creates one **draft** notice to a supplier. Nothing is ever sent: no send route exists (C1).

```json
{"session_id": "…", "site": "NorthRiver", "supplier_id": "uuid", "clause_nos": ["7.2", "9.1"],
 "body": "Dear Brightline Stamping, …", "idempotency_key": "session:supplier:7.2,9.1"}
```

- `site` is re-checked here: the supplier must sit on a **confirmed** path from that site to a vehicle (the exposure
  rule), else `422 supplier_not_on_confirmed_path` (F7). Unknown `clause_nos` → `422 unknown_clause`.
- `body` 1–4000 chars; `clause_nos` 1–10; `idempotency_key` 1–200 chars, unique.
- Same key again → `200` with the existing notice (unchanged); new → `201`.

```json
{"id": "uuid", "session_id": "…", "site": "NorthRiver", "supplier": {"id": "uuid", "name": "Brightline Stamping"},
 "body": "…", "clauses": [{"clause_no": "7.2", "heading": "Notice of supply disruption"}],
 "status": "draft", "label": "draft: needs approval", "approved_at": null, "created_at": "…"}
```

### `GET /api/notices?session_id=` (BL-004)
`{"items": [<notice>]}` for the session, oldest first.

### `POST /api/notices/{id}/approve` (BL-004, UI only)
A person's approval: `status` becomes `approved` (`label`: "approved: not sent"), `approved_at` is set; returns the
notice. `409 already_approved` the second time; `404 notice_not_found`. Approving **does not send** anything.

### `POST /api/activity` (BL-006, agents only)
The model calls of one chat turn: `{"session_id", "message_id", "calls": [{"id" (uuid chosen by the sender), "purpose",
"model", "route", "reason", "escalated", "input_tokens", "output_tokens", "latency_ms", "cost_usd",
"baseline_cost_usd"}]}`, 1 to 100 calls. `201 {"stored": n}`; a call id sent before is not stored again (`stored` counts
only new ones), so a retry is safe. `422` for any other shape (negative numbers, extra fields, a bad id). The agents
service sends one batch per turn before the `done` event and never fails a turn when this call fails.
`purpose` is one of `orchestrator`, `doc_triage`, `doc_extract`, `clauses`, `notice_draft`, `thought_plan`,
`suggestion`. `route` is the routing choice (`agent`, `light`, `typed`, `handwritten`, `low_quality`, `strong`) and
`reason` says why (BR10). `cost_usd` is the call's tokens at list prices; `baseline_cost_usd` is the same tokens at the
strong model. A model with no price stores 0 for both. These are estimates, not a bill.

### `GET /api/activity?session_id=&cursor=&limit=` (BL-006, UI)
`{"items": [<call, oldest first, with message_id and created_at>], "totals": {"calls", "input_tokens", "output_tokens",
"latency_ms" (the calls' times added up), "cost_usd", "baseline_cost_usd", "saving_usd", "saving_pct" (null when the
baseline is 0), "estimated": true}, "next_cursor"}`. `limit` 1 to 200 (default 100). The totals cover the whole session,
whatever the page. `cursor` is opaque; a bad one is `422 invalid_cursor`. Demo reset deletes the records.

**`obligations` card** (BL-004): the `contract_obligations` tool result,
`{"site", "vehicle", "contract": {"title", "version"}, "suppliers": [{"id", "name"}],
"items": [{"supplier": {"id", "name"}, "obligation", "clause_no", "heading", "quote", "verified": true}],
"no_clause": [{"topic", "note"}], "dropped_unverified": 0, "note": null}`. `note` is set (e.g. "no confirmed exposure") when no supplier is on a confirmed path; then `items` is empty. The tool's `site` is optional when a `question` about a right is given (looked up by `q=`). Every `quote` is a whitespace-normalized verbatim
substring of the stored clause body (C4); a claim that fails the check is dropped and counted. `suppliers` are the
suppliers on a confirmed path; `no_clause` lists asked topics no clause covers (g13).

**`notice_draft` card** (BL-004): the `notice_draft` tool result: the notice object above.

## Events (backend → embed-article function)

The backend publishes to the Pub/Sub topic `ag-knowledge-events`. Locally it does an HTTP POST of the same
push-shaped JSON to the function.

- Data JSON: `{"type": "knowledge.article.created", "article_id": "uuid", "bulk": false}`
- Attribute: `event_type=knowledge.article.created`

The function receives the **Pub/Sub push envelope**:

```json
{"message": {"data": "<base64 of the data JSON>", "attributes": {"event_type": "…"}, "message_id": "…",
             "publish_time": "…"}, "subscription": "…"}
```

- `2xx` acknowledges the message.
- `5xx` makes Pub/Sub retry. After 5 attempts the message goes to the dead-letter topic `ag-knowledge-events-dlq`.

---

## Agents API (`/agents`)

### `GET /agents/health`

Returns `{"status": "ok", "sessions": "ok"}`.

### `GET /agents/agents`

```json
{"items": [{"id": "blast_radius", "name": "Line Down", "description": "See your exposure, your runway and your leverage before the line stops.",
  "icon": "support_agent", "model": "gemini-3.5-flash",
  "starter_prompts": [{"title": "Judging", "prompt": "How is Agentic UX scored?"}],
  "tools": [{"name": "search_knowledge", "label": "Search knowledge base", "description": "…"}]}]}
```

`icon` is an icon name: any [Lucide](https://lucide.dev/icons) name in kebab-case or snake_case (`shopping-cart`, `shopping_cart`), or a common Material Symbols name the frontend aliases (`support_agent`, `receipt_long`, `analytics`, …; see `frontend/src/components/ui/Icon.tsx`). An unknown name shows a neutral bot icon.

### `GET /agents/sessions?user_id=…&agent_id=blast_radius`

```json
{"items": [{"id": "…", "agent_id": "blast_radius", "title": "How is Agentic UX scored?", "updated_at": "…"}]}
```

Items are sorted newest first.

### `GET /agents/sessions/{session_id}?user_id=…&agent_id=blast_radius`

```json
{"id": "…", "agent_id": "blast_radius", "title": "…", "messages": [
  {"id": "…", "role": "user", "text": "…", "created_at": "…"},
  {"id": "…", "role": "assistant", "text": "<markdown>", "steps": [Step], "cards": [Card], "sources": [Source],
   "suggestion": "…", "created_at": "…"}]}
```

Returns `404` if the session doesn't exist or belongs to another user. Thoughts are ephemeral and are not returned.

### `DELETE /agents/sessions/{session_id}?user_id=…&agent_id=blast_radius`

Returns `204`.

### `POST /agents/chat/stream` (Server-Sent Events)

Request:

```json
{"agent_id": "blast_radius", "session_id": null, "user_id": "anon-uuid", "message": "Does the NorthRiver fire affect our pickup?",
 "document_ids": []}
```

- `message`: 1–4000 characters.
- `session_id`: `null` creates a new session.
- `document_ids`: optional, 0–5 ids from `POST /api/documents` (BL-003); default `[]`.

The response is `text/event-stream`, with each event written as:

```
event: <type>
data: <json>

```

A `: ping` comment line is sent every 15 s. Events usually arrive in the order below.

| `event` | `data` | Notes |
|---------|--------|-------|
| `session` | `{"session_id": "…", "title": "…"}` | Always first. |
| `thought` | `{"id": "t1", "stage": "search", "text": "Looking for how judges score Agentic UX…"}` | From the thought narrator. Zero or more; never sent after the first `text` event. |
| `step` | Step (below) | Sent with `status: "running"` when a tool or agent starts, then again with the **same `id`** and status `done` or `error`. |
| `text` | `{"delta": "…"}` | Answer text. Append the deltas in order. |
| `card` | `{"id": "<step id>", "kind": "exposure", "data": {…}}` | Structured result of a tool, sent right after that tool's `step` with status `done`. `data` is the tool result **verbatim** (never model text). Kinds: `exposure` (BL-001), `runway` (BL-002), `link_proposals` (BL-003); later `obligations`, `notice_draft`. Zero or more. |
| `sources` | `{"items": [Source]}` | Sent once, after the answer, holding the sources the answer used. |
| `suggestion` | `{"next_prompt": "What trust features do judges look for?"}` | Suggested next question. The UI shows it as the composer placeholder. |
| `done` | `{"message_id": "…", "usage": {"input_tokens": 0, "output_tokens": 0, "llm_calls": 0}, "latency_ms": 0, "model": "gemini-3.5-flash"}` | Always last on success. |
| `error` | `{"code": "…", "message": "…", "retryable": true}` | Sent instead of `done`. The stream ends after it. |

Step:

```json
{"id": "call-abc", "kind": "tool", "name": "search_knowledge", "label": "Searching the knowledge base",
 "status": "running", "args": {"query": "Agentic UX scoring"}, "summary": null,
 "started_at": 1765400000000, "ended_at": null}
```

- `kind` is `"tool"` or `"agent"`.
- `status` is `"running"`, `"done"` or `"error"`.
- `started_at` and `ended_at` are epoch **milliseconds**.
- `summary` is a short result description once the step is done, e.g. `"5 results"`.

Source:

```json
{"n": 1, "title": "How judging works", "url": "https://…", "snippet": "…", "slug": "judging"}
```

Card:

```json
{"id": "call-abc", "kind": "exposure", "data": {"verdict": "cannot_rule_out", "paths": [], "unknowns": []}}
```

- `id` is the id of the tool step that produced it; `kind` picks the UI renderer; unknown kinds are ignored by the UI.
- Cards are saved with the turn, so `GET /agents/sessions/{id}` returns them as `cards` on assistant messages.

`url` (the article's `source_url`) and `slug` may be `null`. `url` can also be a repository path such as
`JUDGING.md`, so the UI renders a link only for `http(s)` URLs.

The answer text cites sources inline as `[1]`, `[2]`, …, and each number matches a source's `n`.
