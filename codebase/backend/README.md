# backend/

REST APIs, deployed to **Cloud Run**. There is one folder per Cloud Run service, and each has its own `Dockerfile`.
Agents live in [`../agents/`](../agents/), and background work lives in [`../jobs/`](../jobs/).

| Folder | Cloud Run service | What it is |
|--------|-------------------|------------|
| [`api/`](api/) | `ag-backend` | FastAPI REST API under `/api`: the knowledge base (pgvector search), feedback, and starting jobs |

## `api/` at a glance

- **Stack:**
  - FastAPI with Pydantic v2 schemas.
  - SQLAlchemy 2 (async) with asyncpg, and Alembic migrations.
  - pgvector on Cloud SQL for PostgreSQL.
  - Gemini embeddings on Vertex AI.
  - uv, ruff and pytest for tooling.
- **Shared code:** [`../packages/common`](../packages/common/) holds the ORM models, chunking and embeddings. The job
  and the function use the same package.
- **Contract:** [`../docs/api-contracts.md`](../docs/api-contracts.md). OpenAPI is served at `/api/docs`.

```
api/
├── app/
│   ├── main.py            create_app(): routers under /api, lifespan (DB engine, embedder, event publisher)
│   ├── core/              settings (env), error shape
│   ├── api/routes/        health, knowledge, feedback, jobs
│   ├── schemas/           Pydantic request/response models
│   ├── services/          knowledge (search, create), events (Pub/Sub | local HTTP), jobs (Cloud Run Admin REST)
│   ├── seed/              built-in knowledge articles (Markdown); idempotent. Domain data comes in through /api/ingest/* (ADR 018)
│   └── migrate.py         entry point of the ag-db-migrate job: alembic upgrade head + article seed
├── migrations/            Alembic (async env; 0001 creates the vector extension, tables, HNSW index)
└── tests/                 unit tests + API tests against Postgres with pgvector (fake embeddings)
```

## How the pieces connect

**Writes.** `POST /api/knowledge/articles` stores the article and its chunks, then publishes
`knowledge.article.created`. In the cloud this goes to Pub/Sub; locally it is an HTTP POST to the function.
[`embed-article`](../jobs/events/embed-article/) receives it and embeds the chunks. If publishing fails, the article
is still saved and the reindex job embeds it later.

**Reads.**
- `POST /api/knowledge/search` embeds the query and runs a cosine-distance query on pgvector.
- An empty result list means "not found". The agent relies on that to say so instead of guessing.

**Jobs.** `POST /api/jobs/reindex` starts the [`reindex-knowledge`](../jobs/scheduled/reindex-knowledge/) Cloud Run
job through the Cloud Run Admin REST API (`ag_common.jobs.run_job`).

**Schema changes.**
1. Edit `packages/common/src/ag_common/models.py`.
2. From `api/`, run `uv run alembic revision -m "…"`.
3. Write the migration and run `uv run alembic upgrade head`.

In the cloud, CI runs migrations through the `ag-db-migrate` job before it deploys the API.

## Run

The whole stack runs from `codebase/` with `python3 scripts/dev.py up`. To run just this API outside Docker,
Postgres must already be running.

From `codebase/`:

```bash
docker compose up -d postgres
```

Then from `api/`:

```bash
cp .env.example .env
```

```bash
uv sync
```

```bash
uv run python -m app.migrate
```

```bash
uv run uvicorn app.main:app --port 8080 --reload
```

## Tests

From `codebase/`:

```bash
python3 scripts/dev.py test backend
```

API tests skip themselves if no Postgres is reachable at `TEST_DATABASE_URL`.

## Rules

- **Models:** Gemini through Vertex AI with the service's own service account. No API keys.
- **Secrets:** `DB_PASSWORD` comes from Secret Manager as an environment variable (see `codebase/infra/secrets.tf`).
  Never commit it.
- **Long or slow work** is published as an event or started as a job. It never runs inside a request.
