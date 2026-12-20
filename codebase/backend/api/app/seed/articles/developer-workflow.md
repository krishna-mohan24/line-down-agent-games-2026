---
title: Developer workflow: ideate, plan, code
source_url: AGENTS.md
tags: workflow, skills, specs
---
# Developer workflow: ideate, plan, code

Teams build spec first, one backlog item at a time, with an AI coding agent.

## The steps

1. **Ideate** (`/ideate`). Turn the idea into `specs/vision.md` and numbered backlog items in wave folders, for
   example `specs/wave-01/BL-001-<slug>.md`. A typical result is three waves and 8–15 items.
2. **Plan, grill, teach** (`/plan-grill-teach specs/wave-01/BL-001-….md`). The AI critiques the item, asks up to five
   decisions, and writes the plan next to it as `BL-001-<slug>.plan.md`.
3. **Code, teach** (`/code-teach specs/wave-01/BL-001-….md`). The AI builds from the plan in slices, validates each
   one, and records the work in `specs/build-log.md` and `specs/slate-brief.md`.
4. **Merge and deploy to dev.** Use a short-lived branch per item, and put the item number in the commit message.
5. **Build and publish the slate** from the slate brief and the build log.

## Sizing a backlog item

An item is one cohesive unit of work that could ship on its own: a vertical slice with 3–7 acceptance criteria and
roughly 1–3 hours of work. If you are running out of time, cut whole backlog items from the last wave, never
acceptance criteria from an item you claim is done.

## Suggested day plan

| Share of the day | Work |
|------------------|------|
| About 10% | Ideate |
| About 25% | Wave 1: a thin end-to-end path deployed to dev |
| About 35% | Wave 2: core agents and focus areas |
| About 15% | Wave 3: hardening and evaluation numbers |
| About 15% | Slate and rehearsal |
