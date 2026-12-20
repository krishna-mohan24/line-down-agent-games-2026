# codebase/infra/

Terraform for the team's Google Cloud project. CI plans and applies it on MARS; nobody applies it from a laptop.
**Agents and people changing it: read [AGENTS.md](AGENTS.md) first** (guardrails G1–G17, hand-back checklist).

## What it builds

```
 Browser ─HTTPS─► global external Application Load Balancer (static IP, managed cert for var.domain or <ip>.nip.io)
                   ├─ /api, /api/*        → serverless NEG → Cloud Run ag-backend  (ingress: internal + LB)
                   ├─ /agents, /agents/*  → serverless NEG → Cloud Run ag-agents   (ingress: internal + LB, SSE 300 s)
                   └─ everything else     → backend bucket (CDN) → GCS ag-frontend-<suffix>
 ag-backend ─► Pub/Sub ag-knowledge-events ─push (OIDC)─► Cloud Run ag-embed-article ─(5 failures)─► ag-knowledge-events-dlq
 Cloud Scheduler (nightly) ─OAuth─► Cloud Run job ag-reindex-knowledge
 CI ─► Cloud Run job ag-db-migrate (Alembic + seed) before each backend deploy
 Every Cloud Run workload ─Direct VPC egress─► Cloud SQL PostgreSQL 17 (private IP; databases app, agents)
 Secret Manager: ag-db-password-app, ag-db-password-agents → env DB_PASSWORD via secret_key_ref
                 ag-app-password (value from the Mars CI/CD variable APP_PASSWORD, via CI) → env APP_PASSWORD
 ag-backend ─objectAdmin─► GCS ag-documents-<suffix> (private, versioned, 90-day soft delete; uploaded supplier documents)
 Artifact Registry ag-apps: backend, agents, reindex-knowledge, embed-article (tag = commit SHA)
```

## Resource map

| File | Creates |
|------|---------|
| `backend.tf` | GCS state backend; bucket and prefix come from CI variables |
| `providers.tf` | Terraform ≥ 1.11, `hashicorp/google ~> 7.0`, `hashicorp/random ~> 3.6`; the project is its own quota project |
| `variables.tf` | `project_id`, `region`, `prefix`, `network`, `subnetwork`, `domain`, `sql_tier`, `sql_deletion_protection`, `scheduler_cron`, `scheduler_time_zone`, `ci_service_account`, `models`, `model_location` |
| `locals.tf` | `data "google_project"` (project number), names, labels, placeholder images, `local.host`, shared env maps; `random_id.suffix` |
| `main.tf` | index comment only |
| `service_accounts.tf` | service accounts `ag-backend`, `ag-agents`, `ag-embed`, `ag-reindex`, `ag-migrate`, `ag-scheduler`, `ag-pubsub-push`, `ag-build`; CI service account `serviceAccountUser` on each; additive project roles (`aiplatform.user`, `cloudtrace.agent`) |
| `artifact_registry.tf` | Docker repository `ag-apps` (keep last 10, delete > 30 days); `artifactregistry.writer` for `ag-build`; bucket `ag-build-src-<suffix>` (label `role=build-source`, 7-day lifecycle; build sources and build logs) with `storage.admin` for `ag-build` |
| `cloud_sql.tf` | instance `ag-pg` (PostgreSQL 17, ENTERPRISE, `db-f1-micro`, private IP only, SSL required, daily backups, deletion protection); databases `app`, `agents`; users `app`, `agents` (random passwords) |
| `secrets.tf` | secrets `ag-db-password-app`, `ag-db-password-agents` + versions; `secretAccessor`: app → backend, embed, reindex, migrate; agents → agents. Secret `ag-app-password` (sign-in gate) with a random placeholder version; CI's `deploy:app-password` adds the team's value from the `APP_PASSWORD` CI/CD variable; `secretAccessor` → backend, agents |
| `cloud_run_backend.tf` | service `ag-backend` (port 8080, 60 s, 1 CPU / 512 MiB, 0–3 instances); `pubsub.publisher` on the events topic; `run.jobsExecutorWithOverrides` on the reindex job |
| `cloud_run_agents.tf` | service `ag-agents` (port 8081, 300 s, 1 CPU / 1 GiB, concurrency 20, `BACKEND_BASE_URL=https://<host>`, `AGENT_MODEL` / `LIGHT_MODEL` / `STRONG_MODEL` from `var.models`) |
| `cloud_run_function.tf` | service `ag-embed-article` (ingress all, IAM required); `run.invoker` for `ag-pubsub-push`; `run.jobsExecutorWithOverrides` on the reindex job |
| `cloud_run_jobs.tf` | jobs `ag-reindex-knowledge` (600 s, 1 retry) and `ag-db-migrate` (backend image, `python -m app.migrate`); `run.invoker` on the reindex job for `ag-scheduler` |
| `scheduler.tf` | Cloud Scheduler job `ag-reindex-nightly` → Cloud Run Admin API `jobs:run` with an OAuth token |
| `pubsub.tf` | topics `ag-knowledge-events`, `ag-knowledge-events-dlq`; push subscription `ag-knowledge-events-push` (OIDC, 5 attempts, backoff 10–600 s); pull subscription `ag-knowledge-events-dlq-pull`; Pub/Sub service agent publisher on the DLQ and subscriber on the push subscription |
| `storage_documents.tf` | private bucket `ag-documents-<suffix>` (label `role=documents`, versioning, 90-day soft delete, no timed delete) for uploaded supplier documents; `storage.objectAdmin` on it for `ag-backend` only (env `DOCUMENTS_BUCKET`) |
| `frontend.tf` | private bucket `ag-frontend-<suffix>` (label `role=frontend`), read only by the LB's service agent; CDN backend bucket `ag-frontend` |
| `load_balancer.tf` | global IP `ag-lb-ip`; serverless NEGs and `EXTERNAL_MANAGED` backend services for backend and agents; URL map `ag-https` (`/` → `/index.html`; 404 → `/index.html` for SPA deep links, frontend only); managed certificate; HTTPS proxy + rule 443; HTTP→HTTPS redirect + rule 80 |
| `outputs.tf` | `url`, `lb_ip`, `documents_bucket`, `frontend_bucket`, `build_source_bucket`, `artifact_registry`, `services`, `jobs`, `pubsub`, `sql_instance`, `sql_private_ip`, `service_accounts` (nothing secret) |
| `tools/policy_check.py` | guardrail checks G1–G17 (run in CI by `infra:policy`) |
| `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` | rules for AI coding agents |

Names are fixed (`local.names`): CI deploys to `ag-backend`, `ag-agents`, `ag-embed-article`, `ag-reindex-knowledge`
and `ag-db-migrate`, and finds the two buckets by label.

## How a change reaches Google Cloud

1. Change `.tf` files on a branch. Before pushing, run `terraform fmt -recursive`, `terraform validate` and
   `python3 tools/policy_check.py --check-docs` (Windows: `py tools\policy_check.py --check-docs`) here.
2. Open a merge request: `preflight` → `infra:validate` + `infra:policy` → `infra:plan`. Read the plan.
3. Merge to `main`. The same jobs run, then start `infra:apply` by hand (CI/CD → Pipelines → the pipeline → play).

If an apply fails part-way, run the pipeline again for a fresh plan; don't retry the old apply job (its plan is stale).
App images are not Terraform's job: CI builds and deploys them automatically on `main` (see `.gitlab-ci.yml`).

## CloudOps out-of-band checklist

Terraform cannot do these: the CI service account cannot enable APIs (G2) or set up the shared VPC. All of them are
needed **before** the first apply.

**1. APIs enabled** in the team project: `run`, `sqladmin`, `servicenetworking`, `compute`, `artifactregistry`,
`cloudbuild`, `secretmanager`, `pubsub`, `cloudscheduler`, `aiplatform`, `cloudtrace`, `logging`, `storage`, `iam`,
`iamcredentials`, `sts` (all `.googleapis.com`).

**2. Cloud Resource Manager API enabled and `roles/resourcemanager.projectIamAdmin` for the CI service account.**
Terraform then looks up the project number (`data "google_project"`) and grants the runtime service accounts their
project-level roles itself, additively (`google_project_iam_member`, `service_accounts.tf`): `roles/aiplatform.user`
for `ag-backend`, `ag-agents`, `ag-embed`, `ag-reindex`, and `roles/cloudtrace.agent` for `ag-agents`. It never
uses `google_project_iam_policy`/`_binding`, which would replace CloudOps' grants (G1). Cloud Build needs no project
role: `ag-build` writes its logs to the Terraform-owned build bucket (`GCS_ONLY`).

**3. Shared VPC:**
- the network and subnet (in `us-central1`) for this project → CI variables `TF_VAR_network`, `TF_VAR_subnetwork`
  (full resource names, see `variables.tf`);
- `roles/compute.networkUser` on that subnet for the **CI service account** and for the **Cloud Run service agent**
  `service-<project number>@serverless-robot-prod.iam.gserviceaccount.com` (Direct VPC egress);
- a **Private Service Access** range and `servicenetworking` connection on the host network (Cloud SQL private IP);
- the subnet must have room for Cloud Run's Direct VPC egress IPs (a /26 or larger is comfortable).

**4. CI service account roles** in the team project: `run.admin`, `cloudsql.admin`, `artifactregistry.admin`,
`cloudbuild.builds.editor`, `storage.admin`, `compute.loadBalancerAdmin`, `resourcemanager.projectIamAdmin`, `compute.networkViewer` (or equivalent
read on the shared VPC), `secretmanager.admin`, `pubsub.admin`, `cloudscheduler.admin`, `iam.serviceAccountAdmin`
(create service accounts and set IAM on them), `serviceusage.serviceUsageConsumer`. It gets `serviceAccountUser`
on the runtime service accounts from Terraform itself (G5).

**5. CI variables** (Settings → CI/CD → Variables), besides the WIF and state ones: `TF_VAR_network`,
`TF_VAR_subnetwork`, copied from VPC network → "Subnets shared to my project" in the console, and the team's
access password `APP_PASSWORD` (masked, hidden, protected; at least 12 characters). `TF_VAR_ci_service_account` comes from `PLATFORM_CI_SA` in `.gitlab-ci.yml`.

**6. Nothing public:** the frontend bucket is private (`storage.publicAccessPrevention` enforced is fine). The load
balancer reads it as its service agent `service-<project number>@https-lb.iam.gserviceaccount.com`, which Terraform
grants `objectViewer` on that bucket only. No `allUsers` grant anywhere (G17).

**7. Budget alert** on the project (billing account admins).

## First deployment


1. **CloudOps prerequisites:** checklist items 1 and 3–7 above are done, and the CI/CD variables listed in the header
   of `.gitlab-ci.yml` are set (WIF, `PLATFORM_CI_SA`, `TF_VAR_project_id`, `TF_VAR_network`,
   `TF_VAR_subnetwork`, `TF_STATE_BUCKET`, `TF_STATE_PREFIX`), plus the team's `APP_PASSWORD` (needed on `main`
   only: `deploy:app-password` fails without it and the backend and agents deploys wait for it).
2. **Open the merge request.** `preflight` must pass (it names any missing variable), then `infra:validate`,
   `infra:policy`, the tests and `infra:plan`. Read the plan: it only creates (no change, replace or destroy).
3. **Merge to `main`.** The pipeline runs the same checks; the build and frontend deploy jobs wait for `infra:apply`
   (the pipeline shows `blocked`).
4. **Start `infra:apply`** in that pipeline. Cloud SQL takes about 10–15 minutes. If it fails once with "principal
   does not exist" for `…@https-lb.iam.gserviceaccount.com`, the load balancer's service agent was not ready yet:
   run the pipeline again. When it succeeds, the same pipeline
   continues by itself: Cloud Build builds the four images, `ag-db-migrate` runs the migrations and the seed, the
   backend, agents, function and reindex job get their images, the reindex job embeds the seed, and the frontend is
   uploaded. If a job fails, fix the cause and use **Run pipeline** on `main`, which builds and deploys everything.
5. **Wait for the certificate.** `gcloud compute ssl-certificates list` until it is `ACTIVE` (usually 15–60 minutes,
   up to about 90). The `nip.io` host resolves to the LB IP by itself; with `var.domain`, point its A record at the
   `lb_ip` output first. The agents' tool calls go through the same host, so they also work only once it is `ACTIVE`.
6. **Verify.** Open the `url` output (`https://<host>`, also in the `infra:apply` log). `https://<host>/api/health`
   and `https://<host>/agents/health` return `"status": "ok"`. `https://<host>/agents/agents` returns `401` before
   you sign in (the gate works). `https://<host>/` and a deep link such as `https://<host>/explore` show the sign-in
   screen. After signing in with `APP_PASSWORD`, the agent list loads and a chat question about a seeded article
   answers with sources.

**Rotating the access password:** change the `APP_PASSWORD` CI/CD variable, then **Run pipeline** on `main`.
`deploy:app-password` stores the new value and rolls new backend and agents revisions. Every existing sign-in ends.

## Rules

- Follow [AGENTS.md](AGENTS.md). Never commit state, plan files, keys or `*.tfvars` with real values.
- If Terraform fails with "API has not been used in project … or it is disabled", ask the organizers to have
  CloudOps enable it; don't work around it. More errors and fixes: `.agents/skills/terraform-gcp/errors.md`.
