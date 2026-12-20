---
title: Building agents on Google Cloud: recommended practices
source_url: AGENTS.md
tags: google-cloud, agents, best-practices
---
# Building agents on Google Cloud: recommended practices

These practices apply whatever agent framework you use.

- **Models.** Call Gemini through Vertex AI with Application Default Credentials and the service's own service
  account. No API keys. Use a Flash model for routing and simple steps and a Pro-class model for hard reasoning, and
  pin model versions.
- **Tools.** Give each tool one clear job, a precise name and description, typed and validated inputs, and structured
  outputs. Tools that change something are idempotent or confirmed. Return errors the model can act on.
- **Grounding.** Answer from your own data (RAG over pgvector, or search) and show sources. Say "not found" rather
  than guess.
- **Human in the loop.** A person approves costly, external or hard-to-undo actions.
- **Guardrails.** Treat user input and retrieved content as untrusted. Check for prompt injection, validate model
  output, and cap loops, tool calls, tokens and time per request.
- **State.** Keep Cloud Run services stateless. Store sessions and agent state in Cloud SQL, keyed by user and session.
- **Security.** One service account per service with only the roles it needs. Secrets in Secret Manager. Cloud SQL over
  a private connection.
- **Observability.** Structured logs to Cloud Logging and traces to Cloud Trace for every model and tool call, with
  latency and token counts.
- **Evaluation.** Keep a small test set of real requests with expected outcomes, run it after every change, and report
  measured numbers.
- **Reliability and cost.** Timeouts and retries with backoff, streaming responses, and a budget alert.
