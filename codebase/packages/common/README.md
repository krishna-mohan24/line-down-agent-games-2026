# packages/common (`ag_common`)

Shared Python code used by the backend API, the reindex job and the embed-article function. These are the three
deployables that touch the `app` database. The agents service does not use this package; it reaches the data through
the backend's REST API.

| Module | What it holds |
|--------|---------------|
| `settings.py` | `DbSettings` (builds the async Postgres URL from `DB_*` env vars) and `GcpSettings` (project, embedding model and location). |
| `db.py` | Creates the async SQLAlchemy engine and session factory. |
| `models.py` | ORM models: `KnowledgeArticle`, `KnowledgeChunk` (pgvector `embedding`, `EMBEDDING_DIM` = 768) and `Feedback`. Alembic in `backend/api/migrations` owns the schema. |
| `chunking.py` | Markdown-aware chunker and `content_hash`. |
| `embeddings.py` | `VertexEmbedder` (Gemini embeddings on Vertex AI, batched, 30 s timeout, retries with backoff) and `FakeEmbedder` (deterministic, for tests and offline work). |
| `indexing.py` | `chunk_article` and `embed_pending_chunks`. Both are idempotent and shared by the backend, the job and the function. |
| `events.py` | The `knowledge.article.created` event, plus helpers to build and parse the Pub/Sub push envelope. |
| `jobs.py` | `run_job`: starts a Cloud Run job execution through the Cloud Run Admin REST API (used by the backend and the function). |
| `logs.py` | JSON logs to stdout in the shape Cloud Logging understands. |

**How services depend on it.** Each service uses a uv path dependency:

```toml
[tool.uv.sources]
ag-common = { path = "../../packages/common", editable = true }
```

Because of that, Docker images are built with `codebase/` as the build context.

**Changing the schema.** Edit `models.py`, then add an Alembic revision in `backend/api/migrations/versions/`.
Changing the embedding size means changing `EMBEDDING_DIM`, a migration and a full reindex.
