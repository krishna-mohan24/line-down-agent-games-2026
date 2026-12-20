# Recipe: Cloud Run job + Cloud Scheduler

Source: `codebase/infra/cloud_run_jobs.tf` and `codebase/infra/scheduler.tf`.
A job starts, works, exits 0/non-zero. Cloud Scheduler starts it through the Cloud Run Admin API with an
**OAuth** token (a Google API, so not OIDC). The scheduler SA holds `roles/run.invoker` on the job only; a service
that passes env overrides (e.g. `ARTICLE_IDS`) needs `roles/run.jobsExecutorWithOverrides` on the job.
Guardrails: G4 (job path is `template[0].template[0].containers[0].image`), G5, G7, G10, G11.

```hcl
resource "google_cloud_run_v2_job" "reindex" {
  name                = local.names.reindex_job
  location            = var.region
  deletion_protection = false
  labels              = local.labels

  template {
    task_count = 1

    template {
      service_account = google_service_account.runtime["reindex"].email
      timeout         = "600s"
      max_retries     = 1

      vpc_access {
        egress = "PRIVATE_RANGES_ONLY"

        network_interfaces {
          network    = var.network
          subnetwork = var.subnetwork
        }
      }

      containers {
        image = local.images.job

        resources {
          limits = {
            cpu    = "1"
            memory = "512Mi"
          }
        }

        dynamic "env" {
          for_each = merge(local.env_gcp, local.env_db_app, local.env_embeddings)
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
  }

  # G4: CI rolls the image with gcloud run jobs update --image.
  lifecycle {
    ignore_changes = [
      client,
      client_version,
      template[0].template[0].containers[0].image,
    ]
  }

  depends_on = [
    google_service_account_iam_member.ci_act_as,
    google_secret_manager_secret_iam_member.db_password_app_accessor,
    google_secret_manager_secret_version.db_password_app,
  ]
}

# Cloud Scheduler's identity may start the reindex job (plain run, no overrides).
resource "google_cloud_run_v2_job_iam_member" "scheduler_runs_reindex" {
  location = google_cloud_run_v2_job.reindex.location
  name     = google_cloud_run_v2_job.reindex.name
  role     = "roles/run.invoker"
  member   = google_service_account.runtime["scheduler"].member
}

resource "google_cloud_scheduler_job" "reindex_nightly" {
  name             = "${local.prefix}-reindex-nightly"
  region           = var.region
  description      = "Nightly run of ${local.names.reindex_job}: embeds chunks that are missing or stale."
  schedule         = var.scheduler_cron
  time_zone        = var.scheduler_time_zone
  attempt_deadline = "320s"

  retry_config {
    retry_count = 1
  }

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.project_id}/locations/${var.region}/jobs/${google_cloud_run_v2_job.reindex.name}:run"

    oauth_token {
      service_account_email = google_service_account.runtime["scheduler"].email
      scope                 = "https://www.googleapis.com/auth/cloud-platform"
    }
  }

  depends_on = [
    google_service_account_iam_member.ci_act_as,
    google_cloud_run_v2_job_iam_member.scheduler_runs_reindex,
  ]
}
```

A one-off job with a different entry point (the migrate job reuses the backend image):

```hcl
      containers {
        image   = local.images.job
        command = ["python", "-m", "app.migrate"]
```

Starting it by hand or from CI: `gcloud run jobs execute ag-<name> --region us-central1 [--wait|--async]`.
Change the schedule with `var.scheduler_cron` / `var.scheduler_time_zone`.
