# Starts the reindex job nightly through the Cloud Run Admin API. A Google API takes an OAuth token, not an OIDC
# token. The scheduler service account holds roles/run.invoker on the job only.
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
