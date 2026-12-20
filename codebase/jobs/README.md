# jobs/

Background work that does not answer a user request directly. Two kinds, one folder each. Inside each, **one
folder per job** with its own `Dockerfile` (or function source) and a short `README.md` saying what triggers it,
what it reads and writes, and how long it may run. Python is preferred; any language is fine.

```
jobs/
├── scheduled/<job-name>/   # runs on a timetable
└── events/<job-name>/      # runs when a Pub/Sub message arrives
```

## scheduled/ · Cloud Scheduler → Cloud Run job

For batch work on a timetable: nightly re-indexing of documents into pgvector, daily reports, clean-ups.

- Code runs as a **Cloud Run job**: it starts, does its work, and exits with status 0 (success) or non-zero (failure).
  No web server.
- **Cloud Scheduler** starts it on a cron schedule by calling the Cloud Run Admin API (`jobs.run`) with a service
  account that may run the job.
- Long work can be split into parallel tasks; each task reads `CLOUD_RUN_TASK_INDEX` and `CLOUD_RUN_TASK_COUNT`.
- Make it safe to run twice: a retry or a manual re-run must not duplicate data.

## events/ · Pub/Sub → Cloud Run function (or job)

For work triggered by something that happened: a file landed in Cloud Storage, an agent finished a step, a request
needs slow follow-up work.

- **Default: a Cloud Run function** with a Pub/Sub trigger (Eventarc). It receives one message, handles it within
  the function timeout, and returns. Good for most event work.
- **Long or heavy work:** the function only validates the message and starts a **Cloud Run job** execution (passing
  the message data as arguments or environment overrides), then returns.
- Pub/Sub delivers **at least once**: handle duplicates (use the message ID or a business key), and set a
  dead-letter topic so a message that keeps failing does not retry forever.
- Cloud Storage events can reach the function directly through Eventarc, without your own topic.

Note: Pub/Sub cannot start a Cloud Run job by itself. Something has to call `jobs.run`, which is why event-driven
work starts in a function.

## Examples in this baseline

| Folder | Kind | Trigger |
|--------|------|---------|
| [`scheduled/reindex-knowledge/`](scheduled/reindex-knowledge/) | Cloud Run job | Cloud Scheduler (nightly), `POST /api/jobs/reindex`, CI after seeding |
| [`events/embed-article/`](events/embed-article/) | Cloud Run function (functions-framework container) | Pub/Sub push subscription, with a dead-letter topic |

Both share `codebase/packages/common` with the backend and build with `codebase/` as the Docker context. Their
Terraform (job, function, service accounts, scheduler, topic, dead-letter topic, push subscription) is in
`codebase/infra/` (`cloud_run_jobs.tf`, `scheduler.tf`, `cloud_run_function.tf`, `pubsub.tf`). To add one, copy the
closest example and follow the `terraform-gcp` skill's recipes.
