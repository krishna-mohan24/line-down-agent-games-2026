# Supplier documents uploaded in the chat (BL-003, ADR 011). PRIVATE bucket owned by the backend: only the backend's
# service account reads and writes it (objectAdmin on this bucket only); the agents service reads page images through
# the backend's API with a Bearer token, so it has no role here. No public URLs (G17). The page images are the
# evidence behind approved links (BR2, BR3), so nothing is deleted on a timer: versioning is on, deleted or replaced
# objects are kept 90 days (soft delete), and the bucket cannot be destroyed while it holds objects.
# The backend gets the name as DOCUMENTS_BUCKET.
resource "google_storage_bucket" "documents" {
  # checkov:skip=CKV_GCP_62: Access logs are not needed for a demo; every upload goes through the backend, which logs it.
  name                        = "${local.prefix}-documents-${random_id.suffix.hex}"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
  labels                      = merge(local.labels, { role = "documents" })

  versioning {
    enabled = true
  }

  soft_delete_policy {
    retention_duration_seconds = 7776000 # 90 days
  }
}

# The backend stores, reads and replaces document pages. On the bucket, never at project level. (G1)
resource "google_storage_bucket_iam_member" "documents_backend_admin" {
  bucket = google_storage_bucket.documents.name
  role   = "roles/storage.objectAdmin"
  member = google_service_account.runtime["backend"].member
}
