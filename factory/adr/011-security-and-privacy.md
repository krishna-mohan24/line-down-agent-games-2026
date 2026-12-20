---
status: accepted
date: 2026-12-17
area: 11. Security and privacy
serves: §10 data sensitivity, C1, C7
---

# 011. Security and privacy

## Context
Given: the shared-password gate (deny-by-default middleware) on every route, Secret Manager for secrets, one
service account per service, Cloud SQL on private IP. Checked for this case: it fits, and every new route sits behind
the gate. New: supplier documents and contract text are confidential client data (§10).

## Options
### 1. Given controls + a private documents bucket owned by the backend
- Good: One owner of document bytes; agents read pages through the backend with a Bearer token, so the agents account needs no bucket role
- Bad: Page bytes travel backend → agents (small: ≤ 5 pages)

### 2. Agents read the bucket directly (gs:// URIs to Gemini)
- Good: Fewer bytes over the network
- Bad: Extra IAM for the agents and Vertex service accounts

## Decision
Chosen: **Given controls + private bucket owned by the backend.** The given controls are accepted (given by the hackathon rules; fit for this case checked by the Architect on 2026-12-17). The bucket follows from the user's upload decision (ADR 009); backend ownership is the Architect's detail within it, listed for the user's review at architecture approval.

## Consequences
- Bucket `${prefix}-documents`: uniform access, public access prevention enforced, no public URLs; backend service account `roles/storage.objectAdmin` on this bucket only.
- Uploads: MIME sniffing and size/page caps (F8); filenames never used as paths.
- No personal data needed; `decided_by` stores the anonymous user id the app already uses.
- Tasks: t01, t11
