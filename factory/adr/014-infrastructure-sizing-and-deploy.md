---
status: superseded by 016 (sizing only; the deploy path stays accepted)
date: 2026-12-17
area: 14. Infrastructure and deploy
serves: §10, scalability, §12 demo
---

# 014. Infrastructure sizing and deploy

## Context
Given: Terraform in `codebase/infra/` applied only by GitLab CI on `main`; Cloud Run services; static frontend on GCS + HTTPS
load balancer. Checked for this case: it fits, except the default sizing. Cloud SQL `db-f1-micro` allows ~25 connections
on a shared core, while the backend alone can open 3 instances × 10 pooled connections; min 0 instances means cold starts on stage.

## Options
### 1. Right-size + connection budget
- Good: Actually scalable within one client: ~100 connections, dedicated core, 10 instances per service
- Bad: ≈ $2–3/day more

### 2. Keep default sizing
- Good: No change
- Bad: Connection ceiling and cold starts

### 3. Min instances only
- Good: Fixes the demo
- Bad: Leaves the ceiling

## Decision
Chosen: **Right-size + connection budget**, decided by the user on 2026-12-17. Deploy path accepted (given by the hackathon rules (agent-games-profile); fit for this case checked by the Architect on 2026-12-17).

## Consequences
- `sql_tier = db-custom-1-3840` (Postgres default max_connections 100 at 3.75 GB: confirm in the console after apply).
- Connection budget (≤ 80): backend 10 instances × (pool 2 + overflow 2) = 40; agents session DB 10 × (1 + 1) = 20; embed function + jobs ≤ 10; migrations 1. Pool sizes set by env vars. Beyond this: Cloud SQL managed connection pooling or a bigger tier.
- Cloud Run: agents and backend `min 1, max 10`; concurrency 20 (agents, long SSE turns) and 40 (backend). Vertex AI quota (requests per minute) is the next limit, not Cloud Run.
- New: documents bucket + IAM (ADR 011), `models.strong` variable → `STRONG_MODEL` env. Plan reviewed before merge; CI applies.
- Tasks: t01, t29
