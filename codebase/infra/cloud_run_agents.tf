# Agents service (ADK). Reached only through the load balancer (/agents/*), like the backend. Streams SSE, so the
# request timeout is 300 s: for serverless NEGs the Cloud Run timeout governs, not the backend service's timeout.
# Agent tools call the backend through the load balancer (BACKEND_BASE_URL = https://<host>): the backend's run.app
# URL accepts only internal and LB traffic, and with PRIVATE_RANGES_ONLY egress a call to the LB's public IP leaves
# straight to the internet and comes back in through the LB. Tool calls fail until the certificate is ACTIVE.
resource "google_cloud_run_v2_service" "agents" {
  name                 = local.names.agents
  location             = var.region
  ingress              = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
  invoker_iam_disabled = true
  deletion_protection  = false
  labels               = local.labels

  template {
    service_account                  = google_service_account.runtime["agents"].email
    timeout                          = "300s"
    max_instance_request_concurrency = 20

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
        container_port = 8081
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "1Gi"
        }
        cpu_idle = true
      }

      dynamic "env" {
        # ADK builds its Gemini clients from GOOGLE_GENAI_USE_VERTEXAI and GOOGLE_CLOUD_LOCATION in the environment.
        for_each = merge(local.env_gcp, {
          GOOGLE_CLOUD_LOCATION     = var.model_location
          GOOGLE_GENAI_USE_VERTEXAI = "true"
          DB_HOST                   = google_sql_database_instance.main.private_ip_address
          DB_PORT                   = local.db_port
          DB_NAME                   = google_sql_database.agents.name
          DB_USER                   = google_sql_user.agents.name
          AGENT_MODEL               = var.models.agent
          LIGHT_MODEL               = var.models.light
          STRONG_MODEL              = var.models.strong
          BACKEND_BASE_URL          = "https://${local.host}"
          ENABLE_TRACING            = "true"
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
            secret  = google_secret_manager_secret.db_password_agents.secret_id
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

  # G4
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
    google_secret_manager_secret_iam_member.db_password_agents_accessor,
    google_secret_manager_secret_version.db_password_agents,
    google_secret_manager_secret_iam_member.app_password_accessor,
    google_secret_manager_secret_version.app_password_placeholder,
  ]
}
