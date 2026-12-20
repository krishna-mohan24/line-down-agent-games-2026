# code-teach · checkpoint formats and phrasing

Read this when composing a checkpoint. Keep checkpoints rare, about the code just written, and anchored to a real
`path:line`. Paths below are illustrations; use the files you actually changed.

## Multiple choice (default)

One question, one wait. Reveal the answer only after the reply.

```
Checkpoint 2/3 · Boundary
Open codebase/agents/app/api/chat.py:30–52.
Which of these should this route NOT do itself?

  A) Validate the request body
  B) Run the pgvector similarity query
  C) Pass the message to the agent runner
  D) Stream the agent's answer back to the browser

(Reply with a letter.)
```

Reveal:

```
Right, B. Retrieval is a tool the agent calls (codebase/agents/app/agents/helpdesk/tools.py:12), so the route stays thin and
the agent decides when to search. That is also how the slide will show Agentic RAG.
```

- 3–4 options, one clearly best (or one clearly wrong for "which should NOT").
- Distractors come from this repo, not textbooks.

## Short free-form (occasional)

For Flow and Risk, where a letter can't capture the reasoning:

```
Checkpoint 3/3 · Flow
A user asks a question the documents don't cover. Trace it through what we just built: what does the agent call,
what comes back, and what does the user see? (2–3 sentences.)
```

## Targets

| Target | Probes | Form |
|---|---|---|
| Locate | Which folder or file owns the change | MCQ |
| Boundary | What this change must not touch | MCQ ("which should NOT") |
| Flow | Request → agent and tools → data → response → failure | Free-form |
| Risk | What breaks if a decision is wrong (model timeout, duplicate Pub/Sub message, missing IAM role) | Free-form or MCQ |
| AC map | Which change or test proves an acceptance criterion | MCQ |
| Read and verify | Did they open the key file | MCQ anchored to `path:line` |
| Agent practice | Guardrail, human approval, grounding, credentials | MCQ |

Small item: 1–2 checkpoints (Locate plus one). Normal: 2–3 (Locate, Flow, Boundary or Risk). Large: up to 4, spread
across slices.

## Praise (right answers)

Short, specific, tied to the code. Vary it.

- "Exactly. Keeping retrieval in a tool is what lets the agent skip it for small talk."
- "Right, and that idempotency key is why a redelivered Pub/Sub message won't create a second order."
- "Good trace. That failure path is what the next slice hardens."

No empty "Great job!".

## Reveal (wrong or partial answers)

Evidence first, one or two sentences, no shaming, no re-quiz.

- "Not quite: it's C. See `codebase/agents/app/api/chat.py:41`; the route only hands off, so the agent logic can be
  tested without HTTP."
- "Close, but the service account, not an API key, authenticates to Vertex AI: `codebase/infra/cloud_run_agents.tf:18` grants
  `roles/aiplatform.user`. That's the Google Cloud practice in AGENTS.md."

## Anti-patterns

- Trivia unrelated to this item ("what does HTTP 201 mean?").
- A checkpoint with no file, line or plan section behind it.
- Two questions in one checkpoint.
- Continuing to quiz after the team opts out.
- Secrets or tokens in a question, an option or a reveal.
