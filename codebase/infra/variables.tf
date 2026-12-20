variable "project_id" {
  type        = string
  description = "The team's GCP project, assigned by CloudOps. Set by the TF_VAR_project_id CI/CD variable; not committed."
}

variable "region" {
  type        = string
  default     = "us-central1"
  description = "Region for regional resources."
}

variable "prefix" {
  type        = string
  default     = "ag"
  description = "Short prefix for every resource name. CI and the apps expect \"ag\"; change it only together with .gitlab-ci.yml. (G6)"

  validation {
    condition     = can(regex("^[a-z][a-z0-9]{1,7}$", var.prefix))
    error_message = "prefix must be 2-8 lowercase letters or digits, starting with a letter, so service account IDs stay within 30 characters."
  }
}

variable "network" {
  type        = string
  description = "Shared VPC network, as a full resource name: projects/<host>/global/networks/<name>. Set by TF_VAR_network (from CloudOps)."
}

variable "subnetwork" {
  type        = string
  description = "Shared VPC subnet in var.region for Direct VPC egress: projects/<host>/regions/<region>/subnetworks/<name>. Set by TF_VAR_subnetwork (from CloudOps)."
}

variable "domain" {
  type        = string
  default     = ""
  description = "Domain for the HTTPS certificate. Empty: use <lb-ip-with-dashes>.nip.io."
}

variable "sql_tier" {
  type        = string
  default     = "db-f1-micro"
  description = "Cloud SQL machine tier (ENTERPRISE edition). db-f1-micro is shared-core, no SLA; db-custom-1-3840 for more headroom."
}

variable "sql_deletion_protection" {
  type        = bool
  default     = true
  description = "Terraform-side deletion protection for the Cloud SQL instance. Keep true. (G11)"
}

variable "scheduler_cron" {
  type        = string
  default     = "0 2 * * *"
  description = "When Cloud Scheduler starts the reindex job."
}

variable "scheduler_time_zone" {
  type        = string
  default     = "Etc/UTC"
  description = "Time zone for scheduler_cron."
}

variable "ci_service_account" {
  type        = string
  description = "The repo's CI service account email (PLATFORM_CI_SA, passed as TF_VAR_ci_service_account). It gets actAs on every runtime service account. (G5)"
}

variable "models" {
  type = object({
    agent     = string
    light     = string
    strong    = string
    embedding = string
  })
  default = {
    agent     = "gemini-3.5-flash"
    light     = "gemini-3.5-flash-lite"
    strong    = "gemini-3.1-pro-preview"
    embedding = "gemini-embedding-001"
  }
  description = "Pinned model IDs: agent reasoning, light steps (thought plan, suggestions), strong (handwritten pages, escalation), embeddings."
}

variable "model_location" {
  type        = string
  default     = "global"
  description = "Vertex AI location for the agents' Gemini calls (GOOGLE_CLOUD_LOCATION). Embeddings use var.region."
}
