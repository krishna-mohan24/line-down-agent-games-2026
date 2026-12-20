# Index of this Terraform root. One file per area; README.md has the full resource map.
#
#   locals.tf              names, labels, placeholder images, the public host name
#   service_accounts.tf    one service account per workload, plus the CI service account's actAs grants (G5)
#   artifact_registry.tf   the ag-apps image repository, the Cloud Build service account and its source bucket
#   cloud_sql.tf           PostgreSQL 17 on a private IP (databases app and agents)
#   secrets.tf             database passwords in Secret Manager
#   cloud_run_backend.tf   ag-backend   (REST API behind the load balancer)
#   cloud_run_agents.tf    ag-agents    (agents, SSE, behind the load balancer)
#   cloud_run_function.tf  ag-embed-article (Pub/Sub push target)
#   cloud_run_jobs.tf      ag-reindex-knowledge and ag-db-migrate
#   scheduler.tf           nightly start of the reindex job
#   pubsub.tf              knowledge events topic, push subscription and dead-letter topic
#   frontend.tf            static site bucket and its CDN backend
#   load_balancer.tf       global HTTPS load balancer, managed certificate, HTTP redirect
#
# Before changing anything here read AGENTS.md (guardrails G1-G17). Every change reaches Google Cloud through a merge
# to main and a manual infra:apply in CI; nobody applies from a laptop.
