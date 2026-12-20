#!/bin/sh
# Runs once, when the local Postgres volume is first created. Mirrors what Terraform creates on Cloud SQL:
# databases `app` (backend, job, function) and `agents` (ADK sessions), one user each.
# `app_test` is for backend API tests. Local passwords only; real ones live in Secret Manager.
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" <<EOSQL
CREATE USER app WITH PASSWORD '${APP_DB_PASSWORD}';
CREATE USER agents WITH PASSWORD '${AGENTS_DB_PASSWORD}';
CREATE DATABASE app OWNER app;
CREATE DATABASE app_test OWNER app;
CREATE DATABASE agents OWNER agents;
EOSQL

# pgvector needs a superuser to install locally (on Cloud SQL the app user may create it itself).
for db in app app_test; do
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$db" -c "CREATE EXTENSION IF NOT EXISTS vector;"
done
