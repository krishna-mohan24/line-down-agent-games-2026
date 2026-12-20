---
status: accepted
date: 2026-12-17
area: 5. Tools and integrations
serves: s01, s02, s04, s05, C1, C2, C7
---

# 005. Skills on demand and tools

## Context
Tools & Skills is an assigned focus area: reusable instructions plus calls to business APIs. The existing tools call
the backend REST API through one pooled client with timeouts, retries and actionable errors.

## Options
### 1. SKILL.md folders + a `load_skill` tool
- Good: Short system prompt every turn; skills are reusable and visible as real artifacts; adding one needs no prompt rewrite
- Bad: One extra tool call when a skill is first needed in a session

### 2. All instructions in the system prompt
- Good: Simplest
- Bad: Pays the tokens every turn; 'skills' only on the slide

### 3. One sub-agent per skill
- Good: Separation
- Bad: Hidden steps (ADR 002)

## Decision
Chosen: **SKILL.md folders + a `load_skill` tool**, decided by the user on 2026-12-17. Same as the Architect's recommendation. During t10 check whether ADK 2.16 ships a native skills toolset; if it does and covers this, use it instead (same decision, native mechanism).

## Consequences
- Skills: `trace-exposure`, `compute-runway`, `read-tracing-document`, `check-supplier-obligations` (in `agents/app/agents/blast_radius/skills/`).
- Tools (prefixed, typed, structured results, errors with a next step): `load_skill`, `graph_trace_exposure`, `erp_runway`, `doc_extract_links`, `contract_obligations`, `notice_draft`.
- **No** tool approves links, sends notices or edits ERP/contract data (C1, C2, C8). Those actions exist only as UI→REST calls by a person.
- ERP is an adapter behind `/api/erp/*` over seeded tables; a real SAP/BigQuery adapter would replace the service, not the tools.
- Tasks: t04, t08, t12, t16
