# Recipe: Cloud Run service behind the load balancer

Source: `codebase/infra/cloud_run_backend.tf` (proven pattern; agents and the function are the same shape).
Guardrails: G4 placeholder image + `ignore_changes`, G5 `depends_on` the actAs grant, G7 password via
`secret_key_ref`, G10 labels, G11 `deletion_protection = false`, G17 LB-only ingress + `invoker_iam_disabled`.

Steps for a new service `ag-<name>`:
1. Add `<name>` to `local.service_accounts` (service_accounts.tf) — that creates the SA and the CI actAs grant.
2. Copy the block, change the name, port, limits and env. Env vars come from merged local maps; keys must be
   static (G13), values may be unknown. `container_port` must be the port the image listens on (Cloud Run sets
   `PORT` to it); Cloud Run's default startup probe is a TCP check on that port.
3. If it reads a secret, grant `secretAccessor` on that secret (see secret.md) and add it to `depends_on`.
4. If browsers reach it, add a serverless NEG, backend service and path rule (lb-static-site.md).
5. Add a CI build/deploy pair in `.gitlab-ci.yml` (copy `build:agents` / `deploy:agents`).
6. Project roles it needs (e.g. `roles/aiplatform.user`) go in `local.project_roles` in `service_accounts.tf` (additive `google_project_iam_member`, G1).

```hcl
resource "google_cloud_run_v2_service" "backend" {
  name                 = local.names.backend
  location             = var.region
  ingress              = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
  invoker_iam_disabled = true
  deletion_protection  = false
  labels               = local.labels

  template {
    service_account                  = google_service_account.runtime["backend"].email
    timeout                          = "60s"
    max_instance_request_concurrency = 40

    scaling {
      min_instance_count = 0
      max_instance_count = 3
    }

    vpc_access {
      egress = "PRIVATE_RANGES_ONLY"

      network_interfaces {
        network    = var.network
        subnetwork = var.subnetwork
      }
    }

    containers {
      image = local.images.service

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle = true
      }

      dynamic "env" {
        for_each = merge(local.env_gcp, local.env_db_app, local.env_embeddings, {
          EVENTS_MODE      = "pubsub"
          EVENTS_TOPIC     = google_pubsub_topic.events.name
          JOBS_MODE        = "cloudrun"
          REINDEX_JOB_NAME = local.names.reindex_job
          REGION           = var.region
        })
        content {
          name  = env.key
          value = env.value
        }
      }

      env {
        name = "DB_PASSWORD"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.db_password_app.secret_id
            version = "latest"
          }
        }
      }
    }
  }

  # G4: CI rolls the image with gcloud run services update --image; gcloud also stamps client/client_version.
  lifecycle {
    ignore_changes = [
      client,
      client_version,
      template[0].containers[0].image,
    ]
  }

  depends_on = [
    google_service_account_iam_member.ci_act_as,
    google_secret_manager_secret_iam_member.db_password_app_accessor,
    google_secret_manager_secret_version.db_password_app,
  ]
}
```

Resource-level grants the backend needs (copy the pattern, never `google_project_iam_*`):

```hcl
# The backend publishes knowledge events (POST /api/knowledge/articles).
resource "google_pubsub_topic_iam_member" "backend_publisher" {
  topic  = google_pubsub_topic.events.id
  role   = "roles/pubsub.publisher"
  member = google_service_account.runtime["backend"].member
}

# The backend starts the reindex job with an ARTICLE_IDS override (POST /api/jobs/reindex).
resource "google_cloud_run_v2_job_iam_member" "backend_runs_reindex" {
  location = google_cloud_run_v2_job.reindex.location
  name     = google_cloud_run_v2_job.reindex.name
  role     = "roles/run.jobsExecutorWithOverrides"
  member   = google_service_account.runtime["backend"].member
}
```

A service that only Google calls (Pub/Sub push) uses `ingress = "INGRESS_TRAFFIC_ALL"`, **no**
`invoker_iam_disabled`, and one `google_cloud_run_v2_service_iam_member` with `roles/run.invoker`: see
pubsub-push-function.md.

SSE / long requests: the serverless NEG ignores the backend service timeout; raise `template.timeout` (agents use
`"300s"`).
