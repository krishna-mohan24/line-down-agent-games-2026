---
status: accepted
date: 2026-12-18
area: 8. Data and state
serves: s01, s08
---

# 018. Domain data enters only through APIs

Extends [008](008-domain-schema.md) and [017](017-edge-source-reference.md); nothing in them is replaced.

## Context
BL-001 shipped the sample supplier map as a JSON file in the backend and loaded it on every deploy. Names from that
data also appeared in prompts, skills and suggested prompts. A real client's data would then live in the repo, and the
product could not be pointed at another client without a code change.

## Options
### 1. Keep the sample in the repo, loaded by the migrate job
- Good: nothing to set up.
- Bad: client data in code and in every deploy; the wave preflight rule (no hardcoded data) fails.

### 2. Client data pack outside the repo, loaded through write APIs
- Good: the repo holds no client data; the same path serves a real ERP feed later; each client is a folder.
- Bad: an empty database until someone loads a pack; a write API to protect.

## Decision
Chosen: **option 2**, decided by the user on 2026-12-18.
- `POST /api/ingest/graph`, `POST /api/ingest/erp` and `POST /api/ingest/terms` take nodes, edges, plans, inventory,
  shipments and the purchase terms (contract, clauses, the suppliers it governs; BL-004). They sit
  behind the access gate. Edge source must be `erp` or `seed`; `document` is rejected, so a link from a document still
  needs a person's approval (BR3). Graph ingest upserts and never deletes or overwrites a document link.
- The loader `codebase/scripts/load_dataset.py` reads a pack folder (`graph.json`, `erp.json`, `terms.json`)
  kept outside the repo and calls those routes. Standard library only.
- The migrate job seeds only the built-in help articles. Prompts, skills and suggested prompts name no site, company or
  vehicle. Tests build their own data (`tests/sample_data.py`).
- The agent never calls the ingest routes (product C8: it changes no ERP data).

## Consequences
- After a fresh deploy the supplier map is empty until the pack is loaded; the operator runs the loader.
- Shipments have no natural key, so a payload's shipments for a part replace that part's open rows. Archiving them
  needs a schema change and is a follow-up.
- A later change moves packs into a private bucket and loads them server-side (`POST /api/ingest/pack`).
