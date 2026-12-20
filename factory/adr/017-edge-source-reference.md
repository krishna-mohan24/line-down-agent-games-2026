---
status: accepted
date: 2026-12-18
area: 8. Data and state
serves: s01, BR2
---

# 017. Edge source reference

Extends [008](008-domain-schema.md); nothing in 008 is replaced.

## Context
BR2 and s01 AC2: every link in an exposure path shows its evidence. Links approved from documents carry their evidence
through `proposal_id` (document, page, quote). Links from ERP data had only the `source` label (`erp`, `seed`,
`document`), which says where a link came from but not which record.

## Options
### 1. Add `edges.source_ref` (text)
- Good: the card can show "ERP sourcing record SR-1042" or "BOM T1-2026 line 14"; cheap; no join.
- Bad: one more column to seed.

### 2. Show the source label only
- Good: no schema change.
- Bad: "Source: ERP" is weak evidence for a judge or a manager.

## Decision
Chosen: **Add `edges.source_ref`**, decided by the user on 2026-12-18. Same as the Architect's recommendation.

## Consequences
- `edges.source_ref text null`: required for `source in ('erp','seed')`, null for `document` (evidence via the proposal).
- Part of migration `0002_domain`.
- Tasks: t02, t03
