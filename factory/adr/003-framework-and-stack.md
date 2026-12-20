---
status: accepted
date: 2026-12-17
area: 3. Framework and stack
serves: all stories
---

# 003. Framework and stack

## Context
The profile gives the stack: Python + FastAPI, React + Vite + TypeScript with SSE, SQLAlchemy + Alembic, Cloud SQL
Postgres + pgvector, Cloud Run. The agent framework is the team's choice, with Google ADK (2.16.1) as default.
Checked for this case: approvals are durable REST actions on stored rows (ADR 009), so we don't need LangGraph's
`interrupt()`; ADK's single-agent mode keeps the existing streaming, narrator and session store.

## Options
### 1. Keep the ADK agents service
- Good: Streaming, narrator, sessions, evals and deploy already work (measured: deployed baseline answers with sources)
- Bad: ADK 2.x Workflow API is new; we use the plain Agent mode

### 2. Switch to LangGraph
- Good: Native interrupts and checkpointer
- Bad: Rewrites streaming and session plumbing in a 5-hour build; needs an ADR with a reason we don't have

## Decision
Chosen: **Keep the ADK agents service and stack**, decided by the user on 2026-12-17 (accepted with the topology question). Stack parts are accepted (given by the hackathon rules).

## Consequences
- Good: zero platform work; all build time goes to the product.
- Bad: tied to ADK's tool-calling behavior; we pin `google-adk==2.16.1`.
- Tasks: none (no setup task: environment, CI and baseline already in place)
