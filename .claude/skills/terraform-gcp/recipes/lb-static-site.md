# Recipe: HTTPS load balancer + static site

Source: `codebase/infra/load_balancer.tf` and `codebase/infra/frontend.tf`. One origin for UI and APIs (no CORS):
`/api*` → backend, `/agents*` → agents, everything else → the private bucket. Managed certificate for `var.domain` or
`<ip-with-dashes>.nip.io`; port 80 redirects to HTTPS.

Add a path for a new service: a serverless NEG + backend service (copy the pair below) and a `path_rule` with both
`/<prefix>` and `/<prefix>/*`. The app mounts its routes under that prefix; the URL map does not rewrite.

Nothing is public (G17). The frontend bucket is private (`public_access_prevention = "enforced"`); the load balancer
reads it as its service agent `service-<project number>@https-lb.iam.gserviceaccount.com`, granted `objectViewer` on
that bucket only. The agent exists only after the first backend bucket, so the grant `depends_on` it; a first apply
that fails with "principal does not exist" just needs a re-run. The site root: a backend bucket answers `/` with a bucket listing (the bucket has no website settings), so a
`/` path rule rewrites it to `/index.html`. SPA deep links: the catch-all `/*` path rule has a
custom error response policy that serves `/index.html` with 200 when the bucket answers 404. It sits on that rule
only, so 404s from `/api` and `/agents` stay real 404s (an app returning "not found" must not get the SPA shell).
`index.html` must be uploaded with `Cache-Control: no-store` (`deploy:frontend`): with a revalidatable copy, a reload
sends `If-None-Match`, the error path gets the bucket's `304`, and the override returns an empty `200` (a blank page).

```hcl
# Global external Application Load Balancer: one HTTPS origin for the UI and both APIs, so there is no CORS.
#   /api, /api/*        -> ag-backend (serverless NEG)
#   /agents, /agents/*  -> ag-agents  (serverless NEG)
#   /                   -> /index.html in the private frontend bucket
#   everything else     -> private frontend bucket (404 -> /index.html for SPA deep links)
# Port 80 redirects to HTTPS. The certificate is Google-managed for local.host and can take up to about 60-90
# minutes to become ACTIVE after the first apply.
resource "google_compute_global_address" "lb" {
  name   = "${local.prefix}-lb-ip"
  labels = local.labels
}

resource "google_compute_region_network_endpoint_group" "backend" {
  name                  = "${local.prefix}-backend-neg"
  region                = var.region
  network_endpoint_type = "SERVERLESS"

  cloud_run {
    service = google_cloud_run_v2_service.backend.name
  }
}

resource "google_compute_region_network_endpoint_group" "agents" {
  name                  = "${local.prefix}-agents-neg"
  region                = var.region
  network_endpoint_type = "SERVERLESS"

  cloud_run {
    service = google_cloud_run_v2_service.agents.name
  }
}

# Serverless NEG backends take no health check, port or timeout: the Cloud Run request timeout governs.
resource "google_compute_backend_service" "backend" {
  name                  = "${local.prefix}-backend"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  protocol              = "HTTPS"

  backend {
    group = google_compute_region_network_endpoint_group.backend.id
  }

  log_config {
    enable      = true
    sample_rate = 1
  }
}

resource "google_compute_backend_service" "agents" {
  name                  = "${local.prefix}-agents"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  protocol              = "HTTPS"

  backend {
    group = google_compute_region_network_endpoint_group.agents.id
  }

  log_config {
    enable      = true
    sample_rate = 1
  }
}

resource "google_compute_url_map" "https" {
  name            = "${local.prefix}-https"
  default_service = google_compute_backend_bucket.frontend.id

  host_rule {
    hosts        = ["*"]
    path_matcher = "main"
  }

  path_matcher {
    name            = "main"
    default_service = google_compute_backend_bucket.frontend.id

    path_rule {
      paths   = ["/api", "/api/*"]
      service = google_compute_backend_service.backend.id
    }

    path_rule {
      paths   = ["/agents", "/agents/*"]
      service = google_compute_backend_service.agents.id
    }

    # The site root. A backend bucket answers "/" with a bucket listing, not index.html (the bucket has no website
    # settings, and Google documents those only for direct website hosting), so rewrite it to the app shell. This also
    # keeps the file listing unreachable.
    path_rule {
      paths   = ["/"]
      service = google_compute_backend_bucket.frontend.id

      route_action {
        url_rewrite {
          path_prefix_rewrite = "/index.html"
        }
      }
    }

    # Everything else is the frontend. SPA deep links (/c/<id>, /explore) have no object in the bucket: the bucket
    # answers 404 and the load balancer serves /index.html with 200, so the React router takes over. The policy sits
    # on this rule only, so a 404 from /api or /agents stays a real 404.
    path_rule {
      paths   = ["/*"]
      service = google_compute_backend_bucket.frontend.id

      custom_error_response_policy {
        error_service = google_compute_backend_bucket.frontend.id

        error_response_rule {
          match_response_codes   = ["404"]
          path                   = "/index.html"
          override_response_code = 200
        }
      }
    }
  }
}

# A new name whenever the host changes, so the new certificate is created before the old one is removed.
resource "random_id" "cert" {
  byte_length = 2

  keepers = {
    host = local.host
  }
}

resource "google_compute_managed_ssl_certificate" "main" {
  name = "${local.prefix}-cert-${random_id.cert.hex}"

  managed {
    domains = [local.host]
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "google_compute_target_https_proxy" "main" {
  name             = "${local.prefix}-https-proxy"
  url_map          = google_compute_url_map.https.id
  ssl_certificates = [google_compute_managed_ssl_certificate.main.id]
}

resource "google_compute_global_forwarding_rule" "https" {
  name                  = "${local.prefix}-https"
  target                = google_compute_target_https_proxy.main.id
  ip_address            = google_compute_global_address.lb.id
  port_range            = "443"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  labels                = local.labels
}

# HTTP: redirect everything to HTTPS.
resource "google_compute_url_map" "http_redirect" {
  name = "${local.prefix}-http-redirect"

  default_url_redirect {
    https_redirect         = true
    redirect_response_code = "MOVED_PERMANENTLY_DEFAULT"
    strip_query            = false
  }
}

resource "google_compute_target_http_proxy" "redirect" {
  name    = "${local.prefix}-http-proxy"
  url_map = google_compute_url_map.http_redirect.id
}

resource "google_compute_global_forwarding_rule" "http" {
  name                  = "${local.prefix}-http"
  target                = google_compute_target_http_proxy.redirect.id
  ip_address            = google_compute_global_address.lb.id
  port_range            = "80"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  labels                = local.labels
}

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
```

The certificate stays `PROVISIONING` until DNS for the host points at the LB IP and the 443 rule exists; it takes
15–90 minutes. Changing `local.host` creates a new certificate first (`random_id.cert` keepers +
`create_before_destroy`).
