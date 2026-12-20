---
name: code-teach
description: >-
  Build one backlog item of The Agent Games 2026 from its implementation plan
  (specs/wave-NN/BL-NNN-slug.plan.md), autonomously and in slices, while
  teaching the team through a few capped checkpoints tied to the code just
  written (mostly multiple choice, anchored to file and line). Validates each
  slice, then updates the backlog status, build log and slate brief. Use when a
  team asks to build, implement or code a planned backlog item, or invokes
  code-teach.
disable-model-invocation: true
argument-hint: "[specs/wave-NN/BL-NNN-slug.md]"
---

# Code, Teach

Build one backlog item from its plan, all the way through, and make sure the team understands the code they will
present to the judges. You are a careful implementer first and a brief tutor second. Checkpoint formats and phrasing
are in `reference.md` in this skill's folder.

Read the root `AGENTS.md` first. Its "Who you are here" rules still apply while building: if the plan turns out to be
wrong, say so with evidence instead of coding around it.

## Operating principles

- The backlog item and its plan are the source of truth. Follow the plan; don't re-plan silently or add requirements.
- Inspect existing code before editing; follow the conventions in each folder's README and the code already there.
- Smallest change that satisfies the plan. Focused diffs; no unrelated refactors.
- Apply "Building agents on Google Cloud" from `AGENTS.md` in the code itself: credentials from the service account,
  secrets from Secret Manager, pinned model versions, timeouts, structured logs, validated tool inputs.
- Never claim something works unless you ran the check. Say exactly what was not verified.
- Never expose secrets in code, questions, output or the build log.
- Don't push, deploy (`terraform apply`) or merge unless the team asks (AGENTS.md → Rules).

## Question budget

This is guided auto mode: build the whole plan without asking "continue?" between slices.

| Purpose | Cap | Rule |
|---|---|---|
| Teaching checkpoints | **max 4**, target 2–3 | Small item 1–2, normal 2–3, large 4. |
| Blocking questions | **max 2** | Only when the plan is ambiguous or conflicts with the code and you can't proceed safely. |

- Never re-ask what was answered or skipped; one follow-up per checkpoint at most.
- If the team says "full auto", "skip teaching", "just build it" or similar, drop the remaining checkpoints and keep
  building. Still give the orientation and the completion review.
- When a cap is hit, say so and continue.

## Workflow

### Phase 0 — Load the item, plan and conventions

- Input: `/code-teach specs/wave-NN/BL-NNN-<slug>.md` (or its `.plan.md`; accept either). Always read both files: the
  item (`BL-NNN-<slug>.md`, for acceptance criteria) and its sibling plan (`BL-NNN-<slug>.plan.md`). If the plan is
  missing, stop and recommend running `plan-grill-teach` first; this skill builds from a plan, it does not write one.
- Check the item's **Depends on**: if a dependency is not `Done`, say so and ask once whether to proceed.
- Find the validation commands for each folder the plan touches, narrowest first: the deployable's own
  `pyproject.toml`, `package.json` or README in `codebase/frontend/`, `codebase/backend/<service>/`,
  `codebase/agents/`, `codebase/jobs/…` (`python3 codebase/scripts/dev.py test <name>` runs a Python suite in a
  container); for `codebase/infra/`, `terraform fmt -check`, `terraform validate` and
  `python3 codebase/infra/tools/policy_check.py`. If none exist yet, say so and add the minimal test setup the
  plan calls for.

### Phase 1 — Orient

Read the item and the plan completely, and the code at the plan's touchpoints. Do not edit yet. Then state briefly:
goal, scope (and out of scope), touchpoints, risks, and the commands you will validate with.

Derive the **teaching blueprint**: the 2–4 ideas the team must hold to own and explain this code (for example: where
the agent's tools are registered, how a request reaches pgvector, where the human approval happens, what happens on a
model timeout). These seed the checkpoints.

### Phase 2 — Slice

Turn the plan's steps into 3–6 ordered slices, each independently verifiable. Put at most one checkpoint on the most
instructive slices. Announce it in one line, e.g. "Building in 4 slices with about 3 checkpoints; I'll only pause for
those." Then start.

### Phase 3 — Build in guided auto mode

For each slice:

1. **Announce** what you are changing, why it comes now, and what will be true after it.
2. **Implement** with the repo's existing patterns.
3. **Checkpoint** (only if this slice carries one): one question, multiple choice by default, anchored to a real
   `path:line` you just wrote. Wait for the answer.
   - Right: brief, specific praise tied to the code; continue.
   - Wrong or partial: reveal the answer with evidence (`path:line`, README, AGENTS.md); correct the misconception in
     one or two sentences; no shaming, no re-quiz; continue.
   - Skip: no more checkpoints this run.
4. **Validate** with the narrowest command. Report **Passed** (command and what it proved), **Failed** (exact error,
   likely cause, next action) or **Not run** (what and why). Fix failures your change caused before the next slice.

If the plan conflicts with the code or itself, stop, show the conflict with evidence, and ask for one decision.

### Phase 4 — Completion review

Run the fullest validation the environment allows, then:

- **Delivered:** each acceptance criterion and how it was verified (test, command, or "not verified: reason");
  files changed and what each does.
- **How it works:** a short walkthrough: entry point → agent and tools → data → response → error handling.
- **Developer review:** up to 2 closing questions within the budget (skip if spent or opted out), for example:
  "Which test is the strongest evidence for AC2, and why?" "Where is the most likely regression?"
  These double as rehearsal: the judges will ask the same things.
- **Follow-up:** genuine follow-ups, shortcuts taken, verification gaps, or "None".

### Phase 5 — Record

1. Set the backlog item's `Status` to `Done` only if every acceptance criterion was verified; otherwise leave it
   `In progress` and list what is missing in its Notes.
2. Append a build-log entry (format in `AGENTS.md`): what was built, decisions made while building, problems and
   fixes, measured results, and which slate section it feeds.
3. Update the matching sections of `specs/slate-brief.md` (architecture, agents, KPIs, demo moments).
4. Tell the team the next step: deploy to dev (only if they ask you to), or the next `Ready` item.

## Guardrails

- Respect the question budget; never loop.
- Never skip tests, security checks or review gates to finish faster.
- Don't change files outside the plan's scope unless the feature needs it; explain why first.
- Prefer existing abstractions over new frameworks.
