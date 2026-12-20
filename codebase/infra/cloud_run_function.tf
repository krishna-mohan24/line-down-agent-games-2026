# Embed-article "function": a Cloud Run service built from functions-framework (decision D11). Pub/Sub pushes
# knowledge events to it with an OIDC token. Ingress is all because the push comes from Google, but the IAM check
# stays on: only the ag-pubsub-push service account may invoke it, so it is not public.
resource "google_cloud_run_v2_service" "embed_function" {
  name                = local.names.embed_function
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false
  labels              = local.labels

  template {
    service_account                  = google_service_account.runtime["embed"].email
    timeout                          = "120s"
    max_instance_request_concurrency = 10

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

  # G4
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

# Only the push subscription's identity may call the function.
resource "google_cloud_run_v2_service_iam_member" "embed_function_push_invoker" {
  location = google_cloud_run_v2_service.embed_function.location
  name     = google_cloud_run_v2_service.embed_function.name
  role     = "roles/run.invoker"
  member   = google_service_account.runtime["pubsub-push"].member
}

# Bulk events: the function starts the reindex job instead of embedding inline.
resource "google_cloud_run_v2_job_iam_member" "embed_runs_reindex" {
  location = google_cloud_run_v2_job.reindex.location
  name     = google_cloud_run_v2_job.reindex.name
  role     = "roles/run.jobsExecutorWithOverrides"
  member   = google_service_account.runtime["embed"].member
}
