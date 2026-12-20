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
