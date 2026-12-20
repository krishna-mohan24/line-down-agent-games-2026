# Backend REST API. Reached only through the load balancer (/api/*): ingress is internal + LB, and the invoker IAM
# check is off, so no allUsers grant is needed (G17). Reaches Cloud SQL over Direct VPC egress.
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
          DOCUMENTS_BUCKET = google_storage_bucket.documents.name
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

      # Shared access password (sign-in gate). "latest" is read when a revision starts; the deploy:app-password CI
      # job adds new versions and rolls a new revision when the value changes.
      env {
        name = "APP_PASSWORD"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.app_password.secret_id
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
      template[0].labels, # deploy:app-password sets app-password-version to roll a revision
    ]
  }

  depends_on = [
    google_service_account_iam_member.ci_act_as,
    google_secret_manager_secret_iam_member.db_password_app_accessor,
    google_secret_manager_secret_version.db_password_app,
    google_secret_manager_secret_iam_member.app_password_accessor,
    google_secret_manager_secret_version.app_password_placeholder,
    google_storage_bucket_iam_member.documents_backend_admin,
  ]
}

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
