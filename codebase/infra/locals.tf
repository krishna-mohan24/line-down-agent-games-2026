# The project's number, for Google-managed service agent emails (Pub/Sub, load balancer). Needs the Cloud Resource
# Manager API, which is enabled in team projects.
data "google_project" "this" {
  project_id = var.project_id
}

locals {
  prefix         = var.prefix
  project_number = data.google_project.this.number

  # G10: every labelable resource carries these.
  labels = {
    app        = "agent-games"
    team       = var.project_id
    env        = "dev"
    managed_by = "terraform"
  }

  # G4: Terraform creates services and jobs with these; CI rolls the real images.
  images = {
    service = "us-docker.pkg.dev/cloudrun/container/hello"
    job     = "us-docker.pkg.dev/cloudrun/container/job:latest"
  }

  # Fixed names. CI (.gitlab-ci.yml) and the apps depend on them.
  names = {
    backend         = "${local.prefix}-backend"
    agents          = "${local.prefix}-agents"
    embed_function  = "${local.prefix}-embed-article"
    reindex_job     = "${local.prefix}-reindex-knowledge"
    migrate_job     = "${local.prefix}-db-migrate"
    events_topic    = "${local.prefix}-knowledge-events"
    events_dlq      = "${local.prefix}-knowledge-events-dlq"
    events_push_sub = "${local.prefix}-knowledge-events-push"
  }

  # Public host name: the team's domain, or <ip-with-dashes>.nip.io for the load balancer's IP.
  host = var.domain != "" ? var.domain : "${replace(google_compute_global_address.lb.address, ".", "-")}.nip.io"

  db_port = "5432"
  env_gcp = {
    GOOGLE_CLOUD_PROJECT = var.project_id
    LOG_FORMAT           = "json"
  }

  # Connection to the app database (the password comes from Secret Manager, never from here). (G7)
  env_db_app = {
    DB_HOST = google_sql_database_instance.main.private_ip_address
    DB_PORT = local.db_port
    DB_NAME = google_sql_database.app.name
    DB_USER = google_sql_user.app.name
  }

  # The vector size (768) is fixed in the schema (ag_common.models.EMBEDDING_DIM), not configurable here.
  env_embeddings = {
    EMBEDDING_MODEL    = var.models.embedding
    EMBEDDING_LOCATION = var.region # embedding models are regional, not on the global endpoint
  }
}

# Suffix for globally unique names (buckets). (G12)
resource "random_id" "suffix" {
  byte_length = 3
}
