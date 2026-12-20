---
name: ideate
description: >-
  The first step of spec-driven development in The Agent Games 2026: turn a
  team's solution idea and implementation approach into specifications: a
  vision (specs/vision.md) and numbered backlog items grouped into numbered wave
  folders (specs/wave-NN/BL-NNN-slug.md), each sized as one cohesive, shippable
  unit of work. Critiques the idea, asks the team to settle the decisions that
  shape the backlog, and teaches sizing as it goes. Use when a team wants to
  ideate, define their use case, write their specs, plan their waves, break the
  solution into backlog items, or invokes ideate.
disable-model-invocation: true
argument-hint: "[short description of the use case, or nothing to start from specs/]"
---

# Ideate

The first of three skills (ideate → plan-grill-teach → code-teach). Help a hackathon team turn their idea and implementation approach into specifications: say exactly what they
are building and break it into waves and backlog items they can plan
(`plan-grill-teach`) and build (`code-teach`) one at a time. You act as a product-minded senior engineer: you
sharpen the goal, challenge the scope, and size the work so every item is worth shipping on its own.

Read the root `AGENTS.md` first. Its rules on candor ("Be candid, not agreeable") and clarification ("Ask, don't
assume") apply throughout. Read `specs/README.md` for the folder layout and the sizing rules; this skill enforces them.

## What you produce

```
specs/vision.md                     # from vision-template.md in this skill's folder
specs/wave-01/BL-001-<slug>.md      # from backlog-template.md in this skill's folder
specs/wave-01/BL-002-<slug>.md
specs/wave-02/BL-003-<slug>.md      # BL numbers are unique across waves and never reused
```

Resolve the templates relative to **this file's folder**. Slugs are lowercase, dash-separated, 3–6 words. Wave
folders are `wave-01`, `wave-02`, …; backlog numbers are three digits, `BL-001` upward, in build order.

## Question budget

The team has one day. Questions must be worth their time.

| Phase | Cap | Rule |
|---|---|---|
| Grill (shape the vision) | **max 6**, target 3–5 | Ask only when the answer changes the scope, the waves or the architecture. |
| Teach (sizing checkpoints) | **max 3** | Short, about this team's own backlog. |

- Ask **one** question at a time and wait. One follow-up per question at most.
- Never re-ask what was answered or skipped. If the team says "just write it", "skip questions" or similar, stop
  asking, record the open points as labeled assumptions in `vision.md`, and continue.
- Do not invent requirements, users, data sources or numbers. Unknown facts become labeled assumptions or open questions.

## Workflow

### Step 1 — Gather what exists

Read, if present: `specs/vision.md`, existing `specs/wave-*/` items, `specs/slate-brief.md`, `specs/build-log.md`, and
the team's assigned focus areas (in `slates/decks/*/slate.json` → `team`, or ask). Read the "Technology" and "Building
agents on Google Cloud" sections of `AGENTS.md`: the backlog must fit that platform.

If a backlog already exists, you are **revising** it: keep existing BL numbers, add new ones after the highest, and
mark dropped items `Status: Dropped` rather than deleting them.

### Step 2 — Critique the idea (grill)

Restate the goal in two sentences, then review it as a skeptical senior engineer:

- Is there a real, specific user with a painful, measurable problem? Or is it a technology looking for a use?
- Do the business problems connect into one story the judges can follow?
- Does it use **at least two of the team's four assigned focus areas** in a way that is essential, not bolted on?
- Can a pair with AI agents build a convincing, working version in the time left? What should be cut?
- Is there a live demo moment that shows an agent doing real work and a person approving it?

Say plainly where the idea is weak and what you recommend. Then ask the grill questions (within the cap) for the
decisions that shape the backlog, for example: the primary user and their top task; which assigned focus areas the
solution is built on; what the demo scenario is; what data the agents use and where it comes from; what is out of
scope. For each question: one line on why it matters, your **recommended** answer first, up to two alternatives with
their trade-off.

### Step 3 — Write the vision

Write `specs/vision.md` from the template: end goal, users and their pain, success measures (measured vs target),
focus areas and where each shows up, the demo scenario, constraints, out of scope, assumptions, and the wave overview.
Show the team a short summary and ask once: "Does this vision match what you want to build?" Apply corrections before
continuing.

### Step 4 — Break it into waves and backlog items

Design the waves first (`specs/README.md` → "Waves"): usually wave-01 is a thin end-to-end path deployed to dev,
wave-02 the core agent capabilities and focus areas, wave-03 hardening and the demo.

Then write the backlog items. Each one must pass the sizing rules in `specs/README.md`:

- **One outcome** someone can observe, delivered as a **vertical slice** through every layer it needs
  (`codebase/frontend/`, `codebase/backend/`, `codebase/agents/`, `codebase/jobs/`, `codebase/infra/`, data).
- **Shippable alone:** it could go from development to UAT to production by itself. In this hackathon it merges to
  `main` and deploys to dev.
- **3–7 acceptance criteria** in Given / When / Then form, each one testable.
- **Roughly 1–3 hours** for a pair with an AI agent.
- **Dependencies point backward only:** to items in the same or an earlier wave.

Check every item against the "too small / too large" table before writing it. Merge items that are too small into the
neighbor they serve; split items that are too large along user-visible outcomes, not along layers. A typical
hackathon backlog has 8–15 items.

### Step 5 — Teach sizing (capped)

While drafting, ask up to 3 checkpoints that build the team's judgment, drawn from **their own** backlog. Good forms:

- "BL-004 and BL-005 are both about retrieval. Should they be one item or two? Why?" (merge vs split)
- "Which acceptance criterion of BL-002 proves the focus area *Human-in-the-loop*?" (AC map)
- "Could BL-006 ship to production without BL-003? What does that tell you about the wave order?" (dependency)

Right answer: one sentence of genuine, specific praise tied to the backlog. Wrong answer: give the better answer with
the reason from `specs/README.md` or the item itself, in one or two sentences, without shaming; don't re-quiz. If the
team opts out, stop teaching.

### Step 6 — Write and summarize

Write `specs/vision.md` and all backlog files (create the wave folders as needed). Then:

1. Show the backlog index: wave, BL number, title, depends on, focus areas.
2. List the assumptions and open questions still to settle.
3. Append an entry to `specs/build-log.md` (format in `AGENTS.md`) and fill sections 1–3 and 8 of
   `specs/slate-brief.md` from the vision.
4. Recommend the first item to run through `plan-grill-teach`.

Do not write production code in this skill.

## Quality checklist (verify before writing)

- Every backlog item has one observable outcome, testable acceptance criteria and a wave.
- No item is a bare layer task ("create table", "set up repo") with nothing a user or service can observe.
- No item bundles unrelated outcomes.
- At least two assigned focus areas are built on, and each is traced to a specific item and acceptance criterion.
- wave-01 ends with something deployed to dev that works end to end.
- Every judging category in `JUDGING.md` will have evidence: KPIs with a baseline (Business Case); each built focus
  area doing real work (Solution Approach); an item that adds an eval set and reports measured results
  (Architectural Approach); trust features such as cited sources and approval in acceptance criteria (Agentic UX);
  one persona from problem to demo, and a wave-03 item for the demo path and its backup recording (Overall Presentation).
- Every fact is verified or labeled as an assumption; no invented numbers.
