# specs/

Spec-driven development: decide **what** to build here before building it in `codebase/` (`frontend/`, `backend/`,
`agents/`, `jobs/`, `infra/`), and keep it current as the design changes.

```
specs/
├── vision.md                         # end goals, users, success measures, focus areas, wave overview
├── wave-01/                          # first wave of work
│   ├── BL-001-<short-slug>.md        # backlog item: one cohesive, shippable unit of work
│   ├── BL-001-<short-slug>.plan.md   # its implementation plan (written by plan-grill-teach)
│   └── BL-002-<short-slug>.md
├── wave-02/
│   └── BL-005-<short-slug>.md        # numbers are unique across all waves
├── build-log.md                      # append-only history of what was built and decided
└── slate-brief.md                    # current facts per slate section; the slate is written from it
```

**Starting point.** `codebase/` ships with a working baseline (the Agent Games Help Desk demo). It is not part of
your build log or slate brief: record only what your team builds or changes. When your vision replaces the demo,
say so in `vision.md` and in a backlog item.

## The flow, and the skill for each step


| Step | Skill | Produces |
|------|-------|----------|
| 1. State the end goal and break it into waves and backlog items | `ideate` | `vision.md`, `wave-NN/BL-NNN-*.md` |
| 2. Critique one backlog item and plan it, learning as you go | `plan-grill-teach` | `wave-NN/BL-NNN-*.plan.md` |
| 3. Build it from the plan, learning as you go | `code-teach` | code, tests, build-log entry |

The skills live in [`../.agents/skills/`](../.agents/skills/). In Claude Code run `/ideate`, `/plan-grill-teach`
and `/code-teach`. In other tools, ask the agent to "use the plan-grill-teach skill on specs/wave-01/BL-001-…".

## Waves

A wave is a group of backlog items that together reach a working, demoable step. Items in a wave can be built in
parallel; a later wave may depend on an earlier one, never the other way round. For a one-day hackathon, plan about
three waves:

| Wave | Typical goal |
|------|--------------|
| `wave-01` | A thin path through the whole system, deployed to dev: chat UI → API → one agent → Gemini → database |
| `wave-02` | The core agent capabilities, including the assigned focus areas the solution is built on |
| `wave-03` | Hardening and the demo: guardrails, evaluation numbers, the demo scenario end to end |

## Backlog items: size them right

Each backlog item is **one cohesive unit of work that could move from development to UAT to production on its own**.
In this hackathon it merges to `main` and deploys to the dev environment only, but size it as if it had to ship alone.

| Too small (merge it into a neighbor) | Right size | Too large (split it) |
|---|---|---|
| A single config change, file or table with no behavior | One outcome a user, operator or another service can observe | More than one outcome a user would describe separately |
| Can't be demonstrated or tested by itself | Testable through its own acceptance criteria (about 3–7) | More than about 8 acceptance criteria |
| Would never be released alone ("add the DB schema") | Includes the code, tests, infra and config it needs to work | The title needs "and" to join unrelated features |
| | A pair with an AI agent finishes it in roughly 1–3 hours | Touches several deployables for unrelated reasons |

A backlog item is a **vertical slice**: "Ask a question and get a grounded answer with sources" (frontend, API,
retrieval, data) is right; "Create the embeddings table" is too small; "Build the knowledge base" is too large.
