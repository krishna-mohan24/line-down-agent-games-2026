---
status: accepted (given by the hackathon rules)
date: 2026-12-17
area: 15. Engineering conventions
serves: all
---

# 015. Engineering conventions

## Context
Given by the profile: contract-first (`codebase/docs/api-contracts.md`, snake_case JSON, the error shape
`{"error": {code, message, retryable}}`), one BL item = one branch `bl-NNN-<slug>` = one MR titled `BL-NNN: …`,
tests next to the code, build log and slate brief in the same commit, cross-platform helper scripts in Python.

## Options
### 1. Adopt the existing conventions
- Good: Consistent with the deployed baseline and CI jobs
- Bad: None for this case

## Decision
Accepted (given by the hackathon rules (agent-games-profile); fit for this case checked by the Architect on 2026-12-17).

## Consequences
- Tool results: `{"error": {...}, "hint": "..."}` on failure , never exceptions to the model.
- Money as `numeric`, quantities as integers, times as UTC `timestamptz`; card data repeats units explicitly.
- MR size: a 1–3 h vertical slice governs (profile: the repo's rules win); BL-001, BL-003 and BL-004 are expected above the plugin's ~400-line guide (see plan.md).
- Tasks: all
