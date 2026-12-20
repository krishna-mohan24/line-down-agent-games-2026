---
title: Repository layout
source_url: README.md
tags: repository, layout, codebase
---
# Repository layout

The repository root holds the rules and the workflow. All deployable code lives in `codebase/`.

| Path | Purpose |
|------|---------|
| `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` | Rules every AI coding agent follows |
| `specs/` | Vision, backlog items and their plans, the build log, and the slate brief |
| `slates/` | The slate toolkit and the team's judging deck |
| `codebase/frontend/` | React chat UI, built to static files and served from Cloud Storage behind an HTTPS load balancer |
| `codebase/backend/api/` | FastAPI REST API (SQLAlchemy, Alembic, pgvector) on Cloud Run |
| `codebase/agents/` | FastAPI + Google ADK agents service on Cloud Run, streaming thoughts, tool steps and answers over SSE |
| `codebase/jobs/scheduled/` | Cloud Run jobs started by Cloud Scheduler or the REST API |
| `codebase/jobs/events/` | Cloud Run functions triggered by Pub/Sub |
| `codebase/packages/common/` | Shared Python code (database models, chunking, embeddings) |
| `codebase/infra/` | Terraform, applied by the GitLab pipeline |
| `codebase/compose.yaml` | Runs the whole stack locally |
