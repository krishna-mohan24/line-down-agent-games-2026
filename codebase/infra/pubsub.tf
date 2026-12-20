# Knowledge events: the backend publishes knowledge.article.created; a push subscription delivers each message to
# the embed-article function with an OIDC token. After 5 failed deliveries a message moves to the dead-letter topic,
# where a pull subscription keeps it for 7 days for inspection.
locals {
  pubsub_service_agent = "serviceAccount:service-${local.project_number}@gcp-sa-pubsub.iam.gserviceaccount.com"
}

resource "google_pubsub_topic" "events" {
  name                       = local.names.events_topic
  labels                     = local.labels
  message_retention_duration = "86400s"
}

resource "google_pubsub_topic" "events_dlq" {
  name                       = local.names.events_dlq
  labels                     = local.labels
  message_retention_duration = "604800s"
}

resource "google_pubsub_subscription" "events_push" {
  name                 = local.names.events_push_sub
  topic                = google_pubsub_topic.events.id
  labels               = local.labels
  ack_deadline_seconds = 120

  push_config {
    push_endpoint = google_cloud_run_v2_service.embed_function.uri

    oidc_token {
      service_account_email = google_service_account.runtime["pubsub-push"].email
      audience              = google_cloud_run_v2_service.embed_function.uri
    }
  }

  dead_letter_policy {
    dead_letter_topic     = google_pubsub_topic.events_dlq.id
    max_delivery_attempts = 5
  }

  retry_policy {
    minimum_backoff = "10s"
    maximum_backoff = "600s"
  }

  expiration_policy {
    ttl = ""
  }

  depends_on = [
    google_service_account_iam_member.ci_act_as,
    google_cloud_run_v2_service_iam_member.embed_function_push_invoker,
  ]
}

# Keeps dead letters so someone can read them (a topic without a subscription drops messages).
resource "google_pubsub_subscription" "events_dlq_pull" {
  name                       = "${local.names.events_dlq}-pull"
  topic                      = google_pubsub_topic.events_dlq.id
  labels                     = local.labels
  message_retention_duration = "604800s"

  expiration_policy {
    ttl = ""
  }
}

# The Pub/Sub service agent forwards failed messages: it must publish to the DLQ and acknowledge on the source
# subscription.
resource "google_pubsub_topic_iam_member" "dlq_publisher" {
  topic  = google_pubsub_topic.events_dlq.id
  role   = "roles/pubsub.publisher"
  member = local.pubsub_service_agent
}

resource "google_pubsub_subscription_iam_member" "push_subscriber" {
  subscription = google_pubsub_subscription.events_push.id
  role         = "roles/pubsub.subscriber"
  member       = local.pubsub_service_agent
}
