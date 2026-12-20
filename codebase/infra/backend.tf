# State lives in the shared GCS state bucket, under this repo's own prefix. The bucket and prefix are not committed:
# CI passes them with -backend-config from the TF_STATE_BUCKET and TF_STATE_PREFIX variables (see .gitlab-ci.yml),
# so this file is the same in every team repo.
terraform {
  backend "gcs" {}
}
