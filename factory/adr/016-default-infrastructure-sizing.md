---
status: accepted
date: 2026-12-18
area: 14. Infrastructure and deploy
serves: §10, §12 demo
---

# 016. Default infrastructure sizing

Supersedes [014](014-infrastructure-sizing-and-deploy.md) for sizing. The deploy path in 014 (Terraform applied only by
GitLab CI on `main`; Cloud Run; static frontend on GCS + load balancer) is unchanged and stays accepted as given.
Also supersedes the "Min 1 instance" consequence of [013](013-cost-and-latency.md); 013's routing decision is unchanged.

## Context
ADR 014 right-sized the defaults (Cloud SQL `db-custom-1-3840`, a connection budget, min 1 / max 10 instances, about
$2–3/day more). The team prefers to keep the default sizing, which is deployed and verified today.

## Options
### 1. Keep the default sizing
- Good: no Terraform sizing change, no extra cost, one less thing to review and apply in a 5-hour build.
- Bad: `db-f1-micro` (~25 connections, shared core) is below what the backend's pools can open under load
  (3 instances × 10); min 0 instances means a cold start after idle.

### 2. Right-size + connection budget (ADR 014)
- Good: ~100 connections, dedicated core, 10 instances per service, no cold starts.
- Bad: cost and an infra change.

## Decision
Chosen: **Keep the default sizing**, decided by the user on 2026-12-18, replacing their earlier choice of option 2.
The Architect's recommendation was option 2.

## Consequences
- Sizing stays as shipped: `sql_tier = db-f1-micro`; agents and backend min 0 / max 3; concurrency 20 / 40; the
  default pools (backend 5 + 5 overflow per instance; ADK session store default).
- Fine for the demo's one user. Not proven beyond it: the slides must not claim load scalability. The documented scale
  path is option 2 plus Cloud SQL managed connection pooling.
- Cold starts: BL-008 warms both services (health checks and one chat turn) a few minutes before presenting.
- Still needed and still in t01 (not sizing): the private documents bucket + backend IAM (ADR 011) and `models.strong` → `STRONG_MODEL` (ADR 004).
- Tasks: t01 (narrowed), t29 (warm-up added)
