# BL-002 · See How Many Days Until the Line Stops and the Revenue at Stake · Implementation Plan

<!-- Written by plan-grill-teach (team choice: no inline teach checkpoints; one quiz at the end of wave 1).
     Paths not yet in the repo are marked (proposed). -->

## 1. Purpose
- Problem being solved: after confirming exposure, the manager needs the deadline: how many production days until the
  Dearborn line runs out of an affected part, and what revenue is at stake.
- Outcome: "How long until the Dearborn line stops?" returns a `runway` card: days per affected part and for the line
  (one decimal, production days), the inputs used, "supplier-held stock not included", and weekly revenue counted once.
- In scope: `GET /api/erp/runway`; `erp_runway` tool; `compute-runway` skill; `RunwayCard`; eval cases g09–g11.
- Out of scope: supplier-held stock (always excluded), live ERP integration, making paths (BL-005).

## 2. Source and Context
- Backlog item: `specs/wave-01/BL-002-runway-and-revenue-at-risk.md`
- Depends on: BL-001's tables, seed, agent, `card` event and graph service (built first, same wave). Branch from `bl-001-…` until it merges.
- Repository areas inspected: as in BL-001's plan, plus the ERP tables it creates.
- Conventions followed: as BL-001.
- Decisions it implements: ADR 001, 005, 008, 009, 010; product BR5 (production days, one decimal), BR6, C5, F4.
- Assumptions (labeled): none open.

## 3. Requirements
- Functional: AC1–AC4 of the backlog item.
- Non-functional: one round trip per question; no estimate when an input is missing (F4).
- Focus areas demonstrated: **Tools & Skills** (AC1–AC4: the `compute-runway` skill + ERP business-API tool).

| Acceptance criterion | Implemented in step | Verified by |
|---|---|---|
| AC1 runway 6.0 production days with inputs (g09) | 1, 2, 3 | backend unit + API test; eval g09 |
| AC2 states supplier-held stock excluded | 1, 3 | API test (field present); UI test (note shown) |
| AC3 revenue counted once with two paths (g10) | 1 | API test: $210M, not $420M; eval g10 |
| AC4 missing ERP data → no estimate (g11) | 1, 3 | API test (`days: null`, `missing`); eval g11 |

## 4. Approach
- In plain language: the backend finds the parts of a vehicle that sit on a confirmed path from the disrupted site
  (reusing BL-001's graph service), then simulates production day by day: each day uses `qty × build rate`; a shipment
  counts only if it arrives before the part runs out. The line's runway is the smallest part runway.
- Flow: question → agent loads `compute-runway` → `erp_runway(vehicle, site, line?)` → backend
  `GET /api/erp/runway?vehicle=&site=&line=` → `card` (kind `runway`) → explanation that repeats only the card's numbers.
- Why: ADR 001 (numbers are rules), BR5/BR6.

## 5. Decisions
| Decision | Chosen | Alternatives | Trade-off | Decided by |
|---|---|---|---|---|
| Unit and precision | Production days (5/week), one decimal | calendar days; whole days | — | team |
| Which parts count as affected | Parts on a confirmed path from the site to the vehicle | all parts of the vehicle | needs the site in the question (the agent keeps it from the conversation) | Architect (follows BR5 "per affected part") |
| Wave-1 verification | Test fixture of the after-approval state | seed it on dev | dev demo shows runway only after BL-005 | team |
| Day simulation | Day-by-day with fractional last day: stock-out at `stock / daily_usage` within the day | closed formula ignoring arrival dates | exact with ETAs | Architect (BR5 "in transit due before stock-out") |

## 6. Technical Design
- Components: backend `app/services/runway.py` (proposed), route `app/api/routes/erp.py` (proposed); agents tool
  `erp_runway` + `skills/compute-runway/SKILL.md` + card extraction for `runway`; frontend `RunwayCard`.
- Interfaces:
  - `GET /api/erp/runway?vehicle=T1%20pickup&site=NorthRiver&line=Dearborn` → `{"vehicle", "site", "unit": "production_days",
    "parts": [{"part", "on_hand", "daily_usage", "in_transit_counted": [{"qty","eta_day"}], "in_transit_excluded": [...], "days": 6.0 | null, "missing": []}],
    "line": {"name": "Dearborn", "days": 6.0, "limiting_part": "…"}, "revenue_weekly_usd": 210000000, "revenue_counted_once": true,
    "excludes": "supplier-held stock"}`. No confirmed path → `parts: []` with `note: "no confirmed exposure"`.
  - ETAs are stored as dates; the service converts them to production-day offsets from `as_of` (weekdays only).
  - Tool `erp_runway(vehicle: str, site: str, line: str | None = None)`.
- Data: BL-001's `inventory`, `shipments`, `production_plans`, `edges (used_in, qty)`; no migration.
- Agent design: same agent; the skill tells it to quote only the card's numbers and to say what's excluded.
- Errors: missing inventory or build rate → that part's `days: null` + `missing: ["on_hand" | "build_rate"]`; the line value then uses the
  parts it can compute and flags the gap.
- Google Cloud resources and IAM: none. Logging: `log_event` with vehicle, parts, latency.

## 7. File-Level Change Plan
| File or path | Change | Why |
|---|---|---|
| `codebase/docs/api-contracts.md` | modify | runway route and `runway` card |
| `codebase/backend/api/app/services/runway.py`, `app/api/routes/erp.py` (proposed) | create | BR5, BR6 |
| `codebase/backend/api/app/main.py` | modify | include router |
| `codebase/agents/app/agents/blast_radius/{tools.py,cards.py,card.py}`, `skills/compute-runway/SKILL.md` (proposed) | modify / create | tool, card, label |
| `codebase/agents/app/clients/backend.py` | modify | `runway()` |
| `codebase/frontend/src/features/chat/components/cards/RunwayCard.tsx` (proposed), `CardRenderer.tsx` | create / modify | card UI |
| `codebase/agents/evals/blast_radius_cases.jsonl` | modify | g09–g11 |

## 8. Implementation Steps
1. Backend t07: runway service + route; unit tests for the simulation (6.0, 7.0, day-9 shipment excluded, missing data).
2. AI t08: tool, skill, card extraction.
3. UI t09: `RunwayCard` (per-part table, line runway highlighted, exclusion note, revenue counted once).
4. QA t10: g09–g11 with the after-approval fixture; story pass; MR.

## 9. Testing and Validation
- Unit and integration: runway simulation table tests; API test with two paths → $210M once; missing data → null.
- Agent evaluation: g09 (6.0 production days, inputs, exclusion), g10 ($210M), g11 (no number for the part without data).
- Edge and failure: zero build rate (treated as missing), shipment due on the stock-out day (counts), no confirmed path.
- Manual check in dev: after BL-005; in wave 1 locally with the fixture.

## 10. Deployment and Rollback
- Reaches dev on merge to `main`; no migration, no Terraform. Rollback: revert the MR.

## 11. Risks and Open Questions
- Risks: the agent must carry the site from the earlier question; if it can't, the tool returns an error with a hint to ask which disruption.
- Questions still open: none.
