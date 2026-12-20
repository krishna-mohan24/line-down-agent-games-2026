---
title: Running the baseline locally
source_url: codebase/README.md
tags: local, docker, setup
---
# Running the baseline locally

The whole stack runs on a laptop with Docker: frontend, backend API, agents service, Postgres with pgvector, and the
embed-article function. The only cloud dependency is Vertex AI for Gemini and embeddings, which uses your own
`gcloud` login.

## Steps

1. Install Docker (Docker Desktop, OrbStack, Podman Desktop or Rancher Desktop) and the Google Cloud CLI.
2. Run `gcloud auth application-default login` and `gcloud config set project <your-project>`.
3. Copy `codebase/.env.example` to `codebase/.env` and set `GOOGLE_CLOUD_PROJECT`.
4. From `codebase/`, run `python3 scripts/dev.py up`. On Windows, run `py scripts/dev.py up`.
5. Open http://localhost:5173.

`python3 scripts/dev.py doctor` checks Docker, your credentials and Vertex AI access, and prints the fix for anything
that is missing.

## Useful commands

- `python3 scripts/dev.py reindex` embeds any chunks that are missing embeddings.
- `python3 scripts/dev.py logs agents` follows one service's logs.
- `python3 scripts/dev.py down` stops everything. Add `--volumes` to also wipe the database.
