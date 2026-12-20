# Recipe: a service account for a new workload

Source: `codebase/infra/service_accounts.tf`. One SA per workload, keys from a static local map (G13), id
`"<prefix>-<key>"` within 6–30 characters (G6). The CI service account gets `roles/iam.serviceAccountUser` on each,
so it can deploy services and jobs that run as them (G5). No keys (G3), no project IAM (G1).

```hcl
# One service account per workload, each with only the roles it needs. Roles are granted on the resource itself
# (secret, topic, job, service, repository, bucket), never on the project. (G1)
# Project-level roles (roles/aiplatform.user, roles/cloudtrace.agent) are out of band:
# CloudOps grants them; see README.md.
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
```

Use it:

```hcl
  template {
    service_account = google_service_account.runtime["<key>"].email
  }

  depends_on = [google_service_account_iam_member.ci_act_as]
```

Grant it roles on resources with `member = google_service_account.runtime["<key>"].member`. A project-level role
(Vertex AI `roles/aiplatform.user`, `roles/cloudtrace.agent`) goes in `local.project_roles` in `service_accounts.tf`,
which grants it with additive `google_project_iam_member` (never `_policy`/`_binding`, G1).
