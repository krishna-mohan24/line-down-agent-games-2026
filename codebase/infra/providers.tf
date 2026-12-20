terraform {
  required_version = ">= 1.11"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 7.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region

  # Bill API calls to the team's own project (its quota project). Some APIs need this set explicitly; the provider
  # does not pick it up from the credentials. Same setup as the CloudOps landing zones. (G8)
  billing_project       = var.project_id
  user_project_override = true
}
