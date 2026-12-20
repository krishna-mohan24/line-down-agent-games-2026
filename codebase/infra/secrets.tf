# Database passwords. Cloud Run reads them with value_source.secret_key_ref; each consuming service account gets
# secretAccessor on its secret only. (G7)
resource "google_secret_manager_secret" "db_password_app" {
  secret_id = "${local.prefix}-db-password-app"
  labels    = local.labels

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_version" "db_password_app" {
  secret      = google_secret_manager_secret.db_password_app.id
  secret_data = random_password.db_app.result
}

resource "google_secret_manager_secret" "db_password_agents" {
  secret_id = "${local.prefix}-db-password-agents"
  labels    = local.labels

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_version" "db_password_agents" {
  secret      = google_secret_manager_secret.db_password_agents.id
  secret_data = random_password.db_agents.result
}

# Everything that uses the app database: backend, embed function, reindex job, migrate job.
resource "google_secret_manager_secret_iam_member" "db_password_app_accessor" {
  for_each = toset(["backend", "embed", "reindex", "migrate"])

  secret_id = google_secret_manager_secret.db_password_app.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.runtime[each.key].member
}

resource "google_secret_manager_secret_iam_member" "db_password_agents_accessor" {
  secret_id = google_secret_manager_secret.db_password_agents.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.runtime["agents"].member
}

# Shared access password for the app's sign-in gate (APP_PASSWORD in backend and agents; see codebase/docs/
# api-contracts.md "Authentication"). The team sets the real value in the Mars CI/CD variable APP_PASSWORD and the
# `deploy:app-password` CI job adds it as a new version. Terraform creates only the secret and a random placeholder
# version that nobody knows, so Cloud Run can start before CI runs and the app stays locked until then (fail closed).
resource "random_password" "app_password_placeholder" {
  length  = 32
  special = false
}

resource "google_secret_manager_secret" "app_password" {
  secret_id = "${local.prefix}-app-password"
  labels    = local.labels

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_version" "app_password_placeholder" {
  secret      = google_secret_manager_secret.app_password.id
  secret_data = random_password.app_password_placeholder.result
}

resource "google_secret_manager_secret_iam_member" "app_password_accessor" {
  for_each = toset(["backend", "agents"])

  secret_id = google_secret_manager_secret.app_password.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.runtime[each.key].member
}
