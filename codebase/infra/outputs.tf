# Outputs shown at the end of every apply. Nothing secret: database passwords stay in Secret Manager. (G7)
output "url" {
  description = "The app's public URL. The certificate may take up to about 60-90 minutes to become ACTIVE."
  value       = "https://${local.host}"
}

output "lb_ip" {
  description = "Load balancer IP. Point var.domain's DNS A record here if you use your own domain."
  value       = google_compute_global_address.lb.address
}

output "documents_bucket" {
  description = "Private bucket for uploaded supplier documents (backend only; label role=documents)."
  value       = google_storage_bucket.documents.name
}

output "frontend_bucket" {
  description = "Bucket the frontend is deployed to (CI finds it by the label role=frontend)."
  value       = google_storage_bucket.frontend.name
}

output "build_source_bucket" {
  description = "Bucket Cloud Build reads uploaded sources from (CI finds it by the label role=build-source)."
  value       = google_storage_bucket.build_source.name
}

output "artifact_registry" {
  description = "Image repository path; images are <this>/<name>:<commit sha>."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.apps.repository_id}"
}

output "services" {
  description = "Cloud Run service names."
  value = {
    backend        = google_cloud_run_v2_service.backend.name
    agents         = google_cloud_run_v2_service.agents.name
    embed_function = google_cloud_run_v2_service.embed_function.name
  }
}

output "jobs" {
  description = "Cloud Run job names."
  value = {
    reindex = google_cloud_run_v2_job.reindex.name
    migrate = google_cloud_run_v2_job.migrate.name
  }
}

output "pubsub" {
  description = "Knowledge events topic, push subscription and dead-letter topic."
  value = {
    topic        = google_pubsub_topic.events.name
    subscription = google_pubsub_subscription.events_push.name
    dead_letter  = google_pubsub_topic.events_dlq.name
  }
}

output "sql_instance" {
  description = "Cloud SQL instance name."
  value       = google_sql_database_instance.main.name
}

output "sql_private_ip" {
  description = "Cloud SQL private IP (reachable only from the VPC)."
  value       = google_sql_database_instance.main.private_ip_address
}

output "service_accounts" {
  description = "Runtime service account emails."
  value       = { for k, sa in google_service_account.runtime : k => sa.email }
}
