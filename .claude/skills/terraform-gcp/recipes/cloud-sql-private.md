# Recipe: Cloud SQL (PostgreSQL 17) on a private IP

Source: `codebase/infra/cloud_sql.tf`. Private IP on the shared VPC (`var.network`), no public IP, SSL required,
Cloud Run connects through Direct VPC egress with a built-in password user. No Cloud SQL connector and no IAM
database auth: both need project-level `roles/cloudsql.client` (G1).

Prerequisites (out of band): a Private Service Access range and `servicenetworking` connection on the host network;
`sqladmin` and `servicenetworking` APIs. The first create takes 10–15 minutes.

Users created through the API are members of `cloudsqlsuperuser`, so migrations can `CREATE EXTENSION vector`.
`deletion_protection` stays on (G11). asyncpg and libpq default to `sslmode=prefer`, which satisfies
`ENCRYPTED_ONLY`.

```hcl
# PostgreSQL 17 with pgvector, private IP only, on the shared VPC. Cloud Run reaches it through Direct VPC egress.
# Needs a Private Service Access range on the host network (CloudOps). The first create takes about 10-15 minutes.
resource "google_sql_database_instance" "main" {
  # checkov:skip=CKV_GCP_79: PostgreSQL 17 is the latest major version available; Checkov's list may lag.
  # checkov:skip=CKV_GCP_110: pgaudit is not needed for a hackathon dev database.
  # checkov:skip=CKV_GCP_111: Statement logging stays off; it would log user content.
  name                = "${local.prefix}-pg"
  database_version    = "POSTGRES_17"
  region              = var.region
  deletion_protection = var.sql_deletion_protection

  settings {
    edition           = "ENTERPRISE"
    tier              = var.sql_tier
    availability_type = "ZONAL"
    disk_type         = "PD_SSD"
    disk_size         = 10
    disk_autoresize   = true
    user_labels       = local.labels

    deletion_protection_enabled = var.sql_deletion_protection

    ip_configuration {
      ipv4_enabled    = false
      private_network = var.network
      ssl_mode        = "ENCRYPTED_ONLY"
    }

    backup_configuration {
      enabled                        = true
      start_time                     = "03:00"
      point_in_time_recovery_enabled = false

      backup_retention_settings {
        retained_backups = 7
      }
    }

    maintenance_window {
      day  = 7
      hour = 4
    }

    database_flags {
      name  = "log_checkpoints"
      value = "on"
    }

    database_flags {
      name  = "log_connections"
      value = "on"
    }

    database_flags {
      name  = "log_disconnections"
      value = "on"
    }

    database_flags {
      name  = "log_lock_waits"
      value = "on"
    }

    database_flags {
      name  = "log_temp_files"
      value = "0"
    }

    database_flags {
      name  = "log_min_duration_statement"
      value = "-1"
    }
  }
}

# Backend, function and jobs: articles, chunks (pgvector), feedback.
resource "google_sql_database" "app" {
  name     = "app"
  instance = google_sql_database_instance.main.name
}

# Agents service: ADK sessions.
resource "google_sql_database" "agents" {
  name     = "agents"
  instance = google_sql_database_instance.main.name
}

# Built-in password users. Users created through the Cloud SQL API are members of cloudsqlsuperuser, so the
# migration can run CREATE EXTENSION vector. Passwords go to Secret Manager (secrets.tf), never to outputs. (G7)
resource "random_password" "db_app" {
  length  = 32
  special = false
}

resource "random_password" "db_agents" {
  length  = 32
  special = false
}

resource "google_sql_user" "app" {
  name     = "app"
  instance = google_sql_database_instance.main.name
  type     = "BUILT_IN"
  password = random_password.db_app.result

  deletion_policy = "ABANDON"
}

resource "google_sql_user" "agents" {
  name     = "agents"
  instance = google_sql_database_instance.main.name
  type     = "BUILT_IN"
  password = random_password.db_agents.result

  deletion_policy = "ABANDON"
}
```

Adding a database for a new service: copy a `google_sql_database` + `random_password` + `google_sql_user` trio, then
a secret (secret.md) and the env block:

```hcl
DB_HOST = google_sql_database_instance.main.private_ip_address
DB_PORT = local.db_port
DB_NAME = google_sql_database.<name>.name
DB_USER = google_sql_user.<name>.name
```
