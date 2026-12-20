# embed-article (Cloud Run function)

Embeds a new knowledge article as soon as the backend creates it. It is triggered by Pub/Sub.

| | |
|---|---|
| **Trigger** | Pub/Sub push subscription `ag-knowledge-events-push` on topic `ag-knowledge-events`, authenticated with an OIDC token for the `pubsub-push` service account (`codebase/infra/pubsub.tf`) |
| **Message** | `{"type": "knowledge.article.created", "article_id": "<uuid>", "bulk": false}`. See `codebase/docs/api-contracts.md` |
| **Does** | Embeds that article's chunks inline. With `bulk: true` it starts the `ag-reindex-knowledge` job instead, which is how "Pub/Sub starts a Cloud Run job" works |
| **Reads / writes** | `knowledge_chunks` in the `app` database |
| **Max runtime** | Well under the push subscription's ack deadline (120 s). Long work goes to the job |
| **Retries** | A 5xx response makes Pub/Sub retry with backoff. After 5 attempts the message goes to `ag-knowledge-events-dlq`. A malformed message is acknowledged and logged, because retrying it can never succeed |
| **Idempotent** | Yes. A redelivered message finds nothing left to embed |

## Why a container, not a source-deployed function

Cloud Run functions are Cloud Run services. Building the image ourselves, with `functions-framework` as the server,
gives the function the same CI path as every other service: Cloud Build, then `gcloud run services update`. It also
avoids the source-upload build, which needs extra APIs and permissions.

The handler uses the **HTTP** signature and unwraps the push envelope itself (`ag_common.events.parse_push_envelope`).
That keeps the code identical locally, where the backend POSTs the same envelope to `http://embed-article:8082/`
inside compose, and in the cloud.

## Run

From `codebase/`, the function is part of the local stack:

```bash
docker compose up embed-article
```

You can also run it on its own from this folder:

```bash
uv run functions-framework --target=handle --port=8082
```

## Tests

```bash
uv run pytest
```
