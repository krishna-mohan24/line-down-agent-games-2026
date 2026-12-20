# Recipe: Artifact Registry + the Cloud Build identity

Source: `codebase/infra/artifact_registry.tf` and `codebase/cloudbuild.yaml`. Images are
`<region>-docker.pkg.dev/<project>/ag-apps/<name>:<commit sha>`. CI submits `codebase/` with
`gcloud builds submit --async` and polls (a synchronous submit fails when the CI SA cannot read the build logs).

The build runs as `ag-build`, not the Compute Engine default SA, so every grant is resource-level: writer on the
repository, `storage.admin` on its own build bucket (found by CI through the label `role=build-source`).
A user-specified build SA needs either Cloud Logging (`roles/logging.logWriter` on the project: out of band, and only
grantable after the first apply creates the SA) or a user-owned logs bucket. This repo uses the bucket
(`options.logging: GCS_ONLY` in cloudbuild.yaml, `--gcs-log-dir` in CI), so the first pipeline can build right
after the first apply. The CI SA needs actAs on `ag-build` (G5, automatic via `local.service_accounts`).

```hcl
# Container images for every app: <region>-docker.pkg.dev/<project>/ag-apps/<name>:<commit sha>. CI builds them with
# Cloud Build (codebase/cloudbuild.yaml) and rolls them out with gcloud; Terraform never sets an app image. (G4)
resource "google_artifact_registry_repository" "apps" {
  # checkov:skip=CKV_GCP_84: Google-managed encryption is enough for demo images; CMEK needs KMS set up by CloudOps.
  location      = var.region
  repository_id = "${local.prefix}-apps"
  format        = "DOCKER"
  description   = "App images built by CI (tag = commit SHA)."
  labels        = local.labels

  cleanup_policy_dry_run = false

  cleanup_policies {
    id     = "keep-last-10"
    action = "KEEP"

    most_recent_versions {
      keep_count = 10
    }
  }

  cleanup_policies {
    id     = "delete-older-than-30-days"
    action = "DELETE"

    condition {
      tag_state  = "ANY"
      older_than = "2592000s"
    }
  }
}

# Cloud Build runs as its own service account (ag-build), not the Compute Engine default one, so every permission it
# needs is granted here on a resource. CI passes it with gcloud builds submit --service-account.
resource "google_artifact_registry_repository_iam_member" "build_writer" {
  location   = google_artifact_registry_repository.apps.location
  repository = google_artifact_registry_repository.apps.name
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.runtime["build"].member
}

# Cloud Build's working bucket: source uploads (gcloud builds submit --gcs-source-staging-dir, under source/) and build
# logs (--gcs-log-dir, under logs/). A bucket Terraform owns, so the build service account can be granted access on it
# instead of a project role: logs in a user-owned bucket need roles/storage.admin on that bucket and no retention
# policy. CI finds it by the label role=build-source and prints the log of a failed build from it.
resource "google_storage_bucket" "build_source" {
  # checkov:skip=CKV_GCP_62: Access logs are not needed for short-lived build sources.
  # checkov:skip=CKV_GCP_78: Build sources are temporary uploads; versioning adds cost and nothing else.
  name                        = "${local.prefix}-build-src-${random_id.suffix.hex}"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true
  labels                      = merge(local.labels, { role = "build-source" })

  lifecycle_rule {
    condition {
      age = 7
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_storage_bucket_iam_member" "build_source_admin" {
  bucket = google_storage_bucket.build_source.name
  role   = "roles/storage.admin"
  member = google_service_account.runtime["build"].member
}
```

CI side (`.gitlab-ci.yml`, `.cloud-build`):

```sh
gcloud builds submit codebase --config codebase/cloudbuild.yaml \
  --substitutions "_DOCKERFILE=${DOCKERFILE},_IMAGE=${IMAGE}" \
  --service-account "projects/${TF_VAR_project_id}/serviceAccounts/${BUILD_SA}" \
  --gcs-source-staging-dir "gs://${STAGING}/source" --async --format='value(id)'
# then poll: gcloud builds describe "$BUILD_ID" --region=global --format='value(status)'
```
