---
status: accepted
date: 2026-12-17
area: 8. Data and state
serves: s01–s06, BR1–BR6, C2, §10
---

# 008. Domain schema

## Context
Given: Cloud SQL for PostgreSQL 17 with pgvector, SQLAlchemy + Alembic, schema owned by backend migrations; ADK sessions in
the separate `agents` database. Open: the domain schema, designed for traversal speed, idempotent writes and growth.
Deployment is one client per Google Cloud project (contracts stay in the client's project, §10), so no tenant column.

## Options
### 1. Normalized domain schema: graph (nodes, edges), staging (documents, link_proposals), ERP (inventory, shipments, production_plans), contracts (contracts, contract_clauses), outputs (notice_drafts, model_calls)
- Good: Each fact once; partial and trigram indexes for the hot paths; idempotency keys on writes
- Bad: ~11 tables in one migration

### 2. JSONB documents per entity
- Good: Fast to start
- Bad: No referential integrity; slow traversal; hard to index numbers

## Decision
Chosen: **Normalized domain schema**, decided by the user on 2026-12-17 (with the graph-model question). Same as the Architect's recommendation.

## Consequences
- Full columns, keys and indexes in architecture.md → Data model. Migrations `0002_domain` (graph, ERP, staging) and `0003_contracts_activity`.
- Hot paths indexed: `edges(dst_id, kind)` and `edges(src_id, kind)` for traversal; `nodes.name` GIN trigram for entity resolution; `contract_clauses.topics` GIN and `embedding` HNSW; `model_calls(session_id, created_at)`.
- Idempotency: documents unique on `sha256`; decisions are conditional updates (`WHERE status IN ('proposed','needs_clarification')`); notices unique on `idempotency_key`.
- Tasks: t02, t11, t15, t23
