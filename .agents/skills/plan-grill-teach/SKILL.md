---
name: plan-grill-teach
description: >-
  Turn one backlog item of The Agent Games 2026 (specs/wave-NN/BL-NNN-slug.md)
  into an implementation plan saved next to it (BL-NNN-slug.plan.md), in three
  phases: Plan & Grill (critique the item against this repo's rules and Google
  Cloud agent practices, and ask the team the blocking questions), Teach (a few
  capped quiz checkpoints while the plan is drafted), and Write. Use when a team
  asks to plan, grill, critique or prepare a backlog item, or invokes
  plan-grill-teach.
disable-model-invocation: true
argument-hint: "[specs/wave-NN/BL-NNN-slug.md]"
---

# Plan, Grill, Teach

Turn one backlog item into a plan the team can build from with `code-teach`, while making sure both engineers
understand it. You act as a practical planner, a skeptical reviewer and a brief tutor, in that order.

Read the root `AGENTS.md` first; its sections "Who you are here", "Technology" and "Building agents on Google Cloud"
are the standards you plan and grill against.

## Operating principles

- Inspect the repository before proposing anything. Prefer what already exists in `codebase/` (`frontend/`,
  `backend/`, `agents/`, `jobs/`, `packages/`, `infra/`), the contracts in `codebase/docs/api-contracts.md` and the
  conventions in each folder's README, over new patterns.
- Do not invent requirements, APIs, schemas or infrastructure. Label every assumption.
- One question at a time; wait for the answer.
- Never write production code in this skill. The deliverable is one plan file.
- Never put secrets, keys or connection strings in a question, an explanation or the plan.

## Question budget

| Phase | Cap | Rule |
|---|---|---|
| Grill | **max 5**, target 2–4 | Only when the answer changes the approach, risk, scope or how an acceptance criterion is met. Zero is fine. |
| Teach | **max 4**, target 2–3 | Scale to the item: small 1–2, normal 2–3, large 4. |

- Never re-ask what was answered or skipped; one follow-up per question at most.
- If the team says "just plan it", "skip questions", "proceed" or similar, stop asking, record the open points as
  labeled assumptions, and continue to the plan.
- When a cap is reached, say you are proceeding and continue. Don't negotiate for more.

## Workflow

### Step 1 — Locate the item and the plan path

- Input: `/plan-grill-teach specs/wave-NN/BL-NNN-<slug>.md`. If not given, list the `Ready` items in `specs/wave-*/`
  and ask which one, recommending the lowest-numbered item whose dependencies are `Done`.
- The plan goes **next to the item**: `specs/wave-NN/BL-NNN-<slug>.plan.md`. Announce this path. If a plan already
  exists there, ask once: revise, overwrite or abort.
- Collect the context: `specs/vision.md`, the items listed in **Depends on** (and their plans), `specs/build-log.md`
  for decisions already made, the READMEs of the folders the item touches, and existing code there.

### Step 2 — Orient

Read the item completely. Give a short orientation, then continue:

- **Goal:** the outcome this item delivers.
- **Scope:** in and out, from the item.
- **Touchpoints:** which deployables and files are likely to change (verified in the repo, or marked proposed).
- **Focus areas:** which assigned focus area this item demonstrates, and which acceptance criterion proves it.
- **Risks and unknowns:** concrete ones only.

### Step 3 — Grill (capped)

First, critique the item itself, citing the file and section:

- **Sizing:** is it still one cohesive unit that could ship alone (`specs/README.md`)? If it is too large or too
  small, say so and recommend the split or merge before planning. That is the team's decision; don't re-plan silently.
- **Fit:** does it conflict with the vision, an earlier item, a decision in the build log, or the rules in `AGENTS.md`?
- **Agent practice:** check it against "Building agents on Google Cloud": model choice and pinning, tool design,
  grounding, human approval for consequential actions, guardrails and prompt-injection, state in Cloud SQL, service
  accounts and secrets, logging and tracing, evaluation set, timeouts and cost. Flag each real gap.

Then find the decisions that change the implementation, and check the repo for an established answer **first**:
the agent framework and how agents are orchestrated; API shape and streaming; the data model and pgvector usage
(embedding model, dimensions, index type); sync vs Pub/Sub; scheduled job vs function; auth; failure handling,
retries and idempotency; which Google Cloud resources and IAM roles are added.

Ask the grill questions within the cap. For each: one line on why it matters, the **recommended** option first, up to
three options with their main trade-off. Wait for the answer. Record every answer, and who gave it, for the plan's
decisions section.

> **Decision: where retrieval runs** — this decides latency and what the agent can cite.
> **Recommended: a retrieval tool the agent calls** (pgvector similarity search in the API service; the agent decides
> when to search and cites results). Alternatives: (2) always retrieve before the model call: simpler, wastes tokens on
> chit-chat; (3) Vertex AI Search: managed, but a second data store next to Cloud SQL.
> Which should we use?

### Step 4 — Teach while drafting (capped)

Draft the plan, and interleave a few checkpoints drawn from **this item**, not generic trivia. In priority order:

1. **Locate:** which folder and file owns the main change?
2. **Boundary:** what must this item deliberately not touch?
3. **Flow:** trace trigger → agent and tools → persistence → response → failure.
4. **Risk:** what breaks if a key decision is wrong?
5. **AC map:** which step proves a given acceptance criterion?

Skip anything settled in the grill. Ask one, wait.

- **Right:** one sentence of genuine praise tied to the plan section being written; continue.
- **Wrong or partial:** give the better answer with evidence (path, README section, AGENTS.md rule) in one or two
  sentences; no shaming, no re-quiz; continue.
- **Skip:** stop teaching for the rest of the run.

### Step 5 — Write the plan

Write the plan in one go with `plan-template.md` (in this skill's folder), every section filled or marked
`Not applicable`. Then:

1. Set the item's `Status` to `Ready` if it was blank, and add the plan file's name to its **Notes**.
2. Append a build-log entry (format in `AGENTS.md`) recording the decisions locked in the grill.
3. Summarize in chat: the plan path, the decisions, the open assumptions, teach score if any (`2/3 solid`), and the
   command to build it: `/code-teach specs/wave-NN/BL-NNN-<slug>.md`.

## Plan quality checklist (verify before writing)

- Specific to this repo and this item; no generic filler.
- Every acceptance criterion maps to an implementation step and a validation step.
- Verified facts are separate from labeled assumptions; paths not yet in the repo are marked (proposed).
- Covers tests, failure handling, the Google Cloud resources and IAM roles added, the dev deployment and rollback.
- Detailed enough to build without redesigning; contains no production code.

## Guardrails

- Respect the question budget. Never loop.
- Never plan around tests, security or review gates.
- Modify only the plan file, the item's Status and Notes, and the build log.
- If requirements conflict with the code or each other, stop, show the conflict with evidence, and ask for one decision.
