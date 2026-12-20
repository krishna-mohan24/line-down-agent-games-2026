---
status: accepted
date: 2026-12-17
area: 9. API contract
serves: s01–s06, C1, C2, C5, C7, F6, F8
---

# 009. Api contract cards and rest approvals

## Context
The chat stream carries text, steps and sources today. Trusted displays (paths, runway inputs, proposals with evidence,
clause quotes, drafts) need structured data, and approvals must be a person's action. Uploads are a few MB, 1–5 pages;
Cloud Run caps a request at 32 MB.

## Options
### 1. One generic `card` SSE event + REST for uploads and decisions
- Good: One contract change for all displays; numbers come from tool results; approvals are idempotent, batched, transactional
- Bad: The UI needs one renderer per card kind

### 2. One SSE event per feature
- Good: Explicit types
- Bad: Five contract changes on both sides

### 3. Approve by chat message
- Good: Natural
- Bad: The model holds the write; weakens C2 and C7

## Decision
Chosen: **`card` event + REST; backend multipart upload with synchronous, parallel page extraction in the chat turn**, decided by the user on 2026-12-17. Same as the Architect's recommendation.

## Consequences
- New SSE event `card` `{"id", "kind": "exposure|runway|link_proposals|obligations|notice_draft", "data": {...}}`, emitted by the adapter from tool results.
- Backend REST: one round trip per tool; batch writes (`POST /api/proposals/decisions`, `POST /api/activity`); cursor pagination on lists. Full table in architecture.md → API contract.
- Upload: `POST /api/documents` multipart (≤ 10 MB, ≤ 5 pages, PNG/JPEG/PDF) → private bucket + row; then the chat turn runs `doc_extract_links`. Scale path (not built): signed-URL upload + Pub/Sub-triggered job.
- `codebase/docs/api-contracts.md` changes first, then both sides.
- Tasks: t04, t05, t11, t19
