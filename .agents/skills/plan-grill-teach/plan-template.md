# BL-NNN · <Title> · Implementation Plan

<!-- Written by plan-grill-teach. Saved next to the backlog item as BL-NNN-<slug>.plan.md.
     Fill every section or write "Not applicable". Label assumptions. Mark paths not yet in the repo as (proposed). -->

## 1. Purpose
- Problem being solved:
- Outcome:
- In scope:
- Out of scope:

## 2. Source and Context
- Backlog item: `specs/wave-NN/BL-NNN-<slug>.md`
- Depends on (and their state):
- Repository areas inspected:
- Conventions followed (folder READMEs, AGENTS.md sections):
- Assumptions (labeled):

## 3. Requirements
- Functional:
- Non-functional (latency, cost, security, reliability):
- Focus areas demonstrated, and the acceptance criterion that proves each:

| Acceptance criterion | Implemented in step | Verified by |
|---|---|---|
| AC1 |  |  |

## 4. Approach
- The solution in plain language:
- End-to-end flow: trigger → agent and tools → persistence → response → failure handling:
- Why this approach:

## 5. Decisions
| Decision | Chosen | Alternatives | Trade-off | Decided by |
|---|---|---|---|---|
|  |  |  |  | team / assumption |

## 6. Technical Design
- Components and responsibilities (frontend, API, agents, tools, jobs):
- Interfaces: endpoints, events and message schemas, tool signatures:
- Data: tables, pgvector columns (embedding model, dimensions, index), migrations:
- Agent design: model and version, prompts, tools, memory and state, guardrails, human approval points:
- Errors, retries, timeouts, idempotency:
- Google Cloud resources and IAM roles added (Terraform in `codebase/infra/`); secrets in Secret Manager:
- Logging and tracing:

## 7. File-Level Change Plan
| File or path | Change | Why |
|---|---|---|
| `path/to/file` | Create / modify / remove |  |

## 8. Implementation Steps
1. 
2. 
3. 

## 9. Testing and Validation
- Unit and integration tests:
- Agent evaluation cases (inputs, expected behavior):
- Edge and failure cases:
- Manual check in the dev environment:

## 10. Deployment and Rollback
- How it reaches dev (merge to `main`, pipeline, Terraform changes):
- Configuration and secrets:
- Rollback:

## 11. Risks and Open Questions
- Risks and mitigations:
- Questions still open:
