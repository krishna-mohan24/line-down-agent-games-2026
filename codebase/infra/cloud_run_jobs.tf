# Cloud Run jobs. Both use Direct VPC egress to reach Cloud SQL. CI rolls their images (G4).

# Re-embeds knowledge chunks that are missing or stale. Started by Cloud Scheduler (nightly), by the backend
# (POST /api/jobs/reindex, with an ARTICLE_IDS override), by the embed function for bulk events, and by CI after
# the seed runs.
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

# Runs Alembic migrations and the idempotent seed (python -m app.migrate) with the backend image. CI updates its
# image and executes it before every backend deploy, so migrations run inside the VPC, next to the database.
resource "google_cloud_run_v2_job" "migrate" {
  name                = local.names.migrate_job
  location            = var.region
  deletion_protection = false
  labels              = local.labels

  template {
    task_count = 1

    template {
      service_account = google_service_account.runtime["migrate"].email
      timeout         = "600s"
      max_retries     = 0

      vpc_access {
        egress = "PRIVATE_RANGES_ONLY"

        network_interfaces {
          network    = var.network
          subnetwork = var.subnetwork
        }
      }

      containers {
        image   = local.images.job
        command = ["python", "-m", "app.migrate"]

        resources {
          limits = {
            cpu    = "1"
            memory = "512Mi"
          }
        }

        dynamic "env" {
          for_each = merge(local.env_db_app, { LOG_FORMAT = "json" })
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

  # G4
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
