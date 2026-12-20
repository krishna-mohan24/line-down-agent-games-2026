# One service account per workload, each with only the roles it needs. Roles are granted on the resource itself
# (secret, topic, job, service, repository, bucket) wherever the resource supports it. The few roles that exist only
# at project level are granted below, additively. (G1)
locals {
  # key => display name. account_id = "<prefix>-<key>": with a prefix of at most 8 characters the longest ID is
  # 8 + 12 = 20 characters, inside the 6-30 limit. (G6)
  service_accounts = {
    backend     = "Backend REST API (Cloud Run ag-backend)"
    agents      = "Agents service (Cloud Run ag-agents)"
    embed       = "Embed-article function (Cloud Run ag-embed-article)"
    reindex     = "Reindex job (Cloud Run job ag-reindex-knowledge)"
    migrate     = "DB migrate job (Cloud Run job ag-db-migrate)"
    scheduler   = "Cloud Scheduler: starts the reindex job"
    pubsub-push = "Pub/Sub push: invokes the embed-article function"
    build       = "Cloud Build: builds and pushes app images"
  }
}

resource "google_service_account" "runtime" {
  for_each = local.service_accounts

  account_id   = "${local.prefix}-${each.key}"
  display_name = each.value
  description  = "Managed by Terraform in codebase/infra."
}

# G5: the CI service account must be able to act as each runtime service account, or creating a service, job,
# scheduler job or push subscription that runs as it fails with "iam.serviceaccounts.actAs denied".
resource "google_service_account_iam_member" "ci_act_as" {
  for_each = google_service_account.runtime

  service_account_id = each.value.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${var.ci_service_account}"
}

# Project-level roles that have no resource to grant on. Only google_project_iam_member: it adds one principal to one
# role and leaves every other grant alone. Never google_project_iam_policy or _binding, which replace the project's
# grants (CloudOps' and the CI service account's own) with Terraform's list. (G1)
locals {
  project_roles = {
    "backend-aiplatform" = { sa = "backend", role = "roles/aiplatform.user" } # embeddings for search
    "agents-aiplatform"  = { sa = "agents", role = "roles/aiplatform.user" }  # Gemini
    "agents-trace"       = { sa = "agents", role = "roles/cloudtrace.agent" } # OpenTelemetry traces
    "embed-aiplatform"   = { sa = "embed", role = "roles/aiplatform.user" }   # embeddings
    "reindex-aiplatform" = { sa = "reindex", role = "roles/aiplatform.user" } # embeddings
  }
}

resource "google_project_iam_member" "runtime" {
  for_each = local.project_roles

  project = var.project_id
  role    = each.value.role
  member  = google_service_account.runtime[each.value.sa].member
}
