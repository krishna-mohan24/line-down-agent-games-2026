# reindex-knowledge (Cloud Run job)

Embeds every knowledge chunk that has no embedding yet, or whose text changed after it was embedded, and then exits.
It is the safety net behind the embed-article function, and the fastest way to embed a freshly seeded database.

| | |
|---|---|
| **Triggers** | Cloud Scheduler nightly at 02:00 UTC (`codebase/infra/scheduler.tf`); `POST /api/jobs/reindex` on the backend; CI right after `ag-db-migrate` seeds the database; the embed-article function for `bulk` events |
| **Reads / writes** | `knowledge_chunks` in the `app` database (rows with `embedding IS NULL` or a stale `embedded_hash`), then writes the vectors |
| **Calls** | Vertex AI embeddings (`EMBEDDING_MODEL`, 768 dimensions) |
| **Max runtime** | 10 minutes (task timeout 600 s, 1 retry) |
| **Idempotent** | Yes. A second run embeds nothing new |
| **Parallelism** | Set `task_count` on the job to split the work. A chunk goes to task `chunk_id % CLOUD_RUN_TASK_COUNT`, compared with `CLOUD_RUN_TASK_INDEX` |

## Starting it with plain REST

Any caller with `roles/run.invoker` on the job can start it this way. To pass overrides, the caller needs
`roles/run.jobsExecutorWithOverrides`.

```bash
curl -X POST -H "Authorization: Bearer $(gcloud auth print-access-token)" -H "Content-Type: application/json" \
  "https://run.googleapis.com/v2/projects/PROJECT/locations/us-central1/jobs/ag-reindex-knowledge:run" \
  -d '{"overrides":{"containerOverrides":[{"env":[{"name":"ARTICLE_IDS","value":"<uuid>"}]}]}}'
```

The backend does the same thing in `codebase/backend/api/app/services/jobs.py`. Cloud Scheduler uses the same URL
with an OAuth token.

## Locally

The job runs once automatically when you start the stack, right after the seed. Run it again by hand at any time.

From `codebase/`:

```bash
docker compose run --rm reindex
```

Without Docker, from this folder:

```bash
uv run python -m reindex.main
```

## Tests

```bash
uv run pytest
```
