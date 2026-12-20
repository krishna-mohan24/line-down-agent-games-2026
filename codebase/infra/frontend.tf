# Static frontend (Vite build) in a PRIVATE bucket. CI uploads codebase/frontend/dist here with gcloud storage rsync
# and finds the bucket by the label role=frontend. Only the load balancer reads it: its service agent gets
# objectViewer on this bucket, so nothing is public (org policy storage.publicAccessPrevention is enforced). (G17)
resource "google_storage_bucket" "frontend" {
  # checkov:skip=CKV_GCP_62: Access logs are not needed for a public demo site; LB logs cover requests.
  # checkov:skip=CKV_GCP_78: The site is rebuilt from git on every deploy; versioning adds cost and nothing else.
  name                        = "${local.prefix}-frontend-${random_id.suffix.hex}"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true
  labels                      = merge(local.labels, { role = "frontend" })
}

resource "google_compute_backend_bucket" "frontend" {
  name        = "${local.prefix}-frontend"
  bucket_name = google_storage_bucket.frontend.name
  enable_cdn  = true

  cdn_policy {
    cache_mode        = "CACHE_ALL_STATIC"
    default_ttl       = 3600
    max_ttl           = 86400
    client_ttl        = 3600
    serve_while_stale = 86400
  }
}

# The load balancer reads the private bucket as its Google-managed service agent. That agent only exists once the
# project has a backend bucket, so this grant waits for it. If the first apply still fails with "principal does not
# exist", the agent was not ready yet: re-run the pipeline. objectViewer (get + list) makes a missing object a 404,
# which the URL map turns into index.html for SPA deep links (load_balancer.tf).
resource "google_storage_bucket_iam_member" "frontend_lb_read" {
  bucket = google_storage_bucket.frontend.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:service-${local.project_number}@https-lb.iam.gserviceaccount.com"

  depends_on = [google_compute_backend_bucket.frontend]
}
