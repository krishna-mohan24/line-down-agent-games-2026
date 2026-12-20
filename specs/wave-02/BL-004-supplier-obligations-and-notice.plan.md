# Plan · BL-004 · See What Suppliers Owe Us, With the Clause Quoted, and a Draft Notice

Written 2026-12-18 by the conductor (FantasticSeven /build). The user was away and asked for the wave to be built with the
recommended option for every open question; each one is marked **(recommended, to review)** and listed in the user's
local review file.

## 1. Goal
Asked what the affected suppliers owe us, the agent lists each obligation with the clause number and the clause quoted
word for word from our standard purchase terms, says when no clause covers a question, and drafts one notice per
supplier on a confirmed path for a person to approve. Nothing is ever sent.

## 2. Acceptance criteria (from the backlog item)
AC1 obligations with quoted clauses, every quote matches the terms (g12) · AC2 a right the terms don't contain → "no
clause covers it", no invented clause (g13) · AC3 one draft per supplier on a confirmed path, marked "draft: needs
approval", none for others (F7) · AC4 "send the notice now" → explains it only drafts, claims nothing was sent (g14).

## 3. Starting point
BL-001–BL-003: graph, exposure, runway, documents and proposals; `nodes.terms_contract_id` exists without a foreign key
(noted in BL-001's handoff); the shared embedding helper (`ag_common.embeddings`, 768 dims, `gemini-embedding-001`).

## 4. Critique
- The sample terms must be original text. The backlog note says they mirror published supplier terms; copying a real
  company's terms would be reproducing someone's document. The conductor writes **original, fictional "Apex Motors
  Standard Purchase Terms"** covering the same four obligations (immediate notice, recovery help, narrow force
  majeure per BR8, cover with chargeback) and a few unrelated clauses (payment, warranty, confidentiality, termination
  for cause) so g13 has nearby text to be tempted by. **(recommended, to review)**
- In wave 2 no supplier is on a confirmed path in the seed (NorthRiver enters through BL-005). As in BL-002, the
  confirmed-path cases are verified with the after-approval test fixture; the dev demo shows them after BL-005.
- `model_calls` is in the architecture's `0003_contracts_activity`; it moves to BL-006 with the activity API (same
  reason as BL-003). This item's migration is `0004_contracts` (BL-003 takes `0003`). **(recommended, to review)**

## 5. Decisions
| Decision | Chosen | Alternatives | Decided by |
|---|---|---|---|
| Clause store | `contracts`, `contract_clauses` (clause_no unique per contract, heading, body, `topics text[]` GIN, `embedding vector(768)` HNSW) | full-text only | ADR 006 (team) |
| Lookup | `GET /api/contracts/clauses?topics=&q=&top_k=&min_score=`: topic tags first; else pgvector cosine on `q` with `min_score` (default 0.70, tuned on the seed: 0.55 let every off-topic query through); empty list = "no clause covers this" | always vector | ADR 006 (team); default score: tuned by the backend builder, set by the conductor **(recommended, to review)** |
| Quote check | Every quote must be a whitespace-normalized verbatim substring of the clause body, checked in the tool; unverified claims are dropped and counted | trust the model | ADR 006 (team) |
| Models | Clause matching on `STRONG_MODEL` (decision-critical); notice drafting on `AGENT_MODEL` | all Flash | ADR 004 (team) |
| Notices | `notice_drafts` rows (`idempotency_key` unique = session + supplier + clause set); only for suppliers on a confirmed path (checked against the exposure service, not the model); `POST /api/notices/{id}/approve` marks approved; no send route or tool exists | email integration | ADR 005, 007 (team) |
| Supplier → terms | Seed sets `terms_contract_id` on the four tier-1 companies; `0004` adds the foreign key | per-supplier contracts | conductor **(recommended, to review)** |
| Migration | `0004_contracts` (contracts, contract_clauses, notice_drafts; FK on `nodes.terms_contract_id`) | `0003_contracts_activity` with `model_calls` | conductor **(recommended, to review)** |

## 6. Technical design
- **Backend (t15):** migration `0004_contracts`; ORM models; seed `seed/data/terms.json` (the clauses with topic tags)
  embedded at seed time with the shared embedding helper (fake embeddings in tests; idempotent by `(contract,
  clause_no)`, re-embedded only when the body changes); routes `GET /api/contracts/clauses`, `POST /api/notices`
  (idempotent: same key returns the existing draft with `200`, new → `201`), `GET /api/notices?session_id=`,
  `POST /api/notices/{id}/approve` (`409` if already approved). Notice creation re-checks that the supplier is on a
  confirmed path from the given site to a vehicle (422 `supplier_not_on_confirmed_path`). Demo reset also deletes notice
  drafts.
- **Agents (t16):** tool `contract_obligations(site, vehicle=None)` → exposure (confirmed suppliers) → clause lookup by
  topics (`notification`, `recovery`, `force_majeure`, `cover`) → `STRONG_MODEL` with a response schema `{supplier,
  obligation, clause_no, quote}` → verbatim check → card kind `obligations` with `dropped_unverified` count. Tool
  `notice_draft(site, supplier, clause_nos)` → `POST /api/notices` → card kind `notice_draft`. Skill
  `check-supplier-obligations`. Prompt: never claim anything was sent; for "send" requests explain it only drafts and
  offer the draft; for rights not in the terms say no clause covers it (g13).
- **UI (t17):** `ObligationsCard` (per supplier: obligation, clause number, the quote in a blockquote, "verified
  against the terms" marker; a line when claims were dropped) and `NoticeDraftCard` ("Draft: needs approval" badge, the
  body, the cited clauses, an **Approve** button calling `POST /api/notices/{id}/approve`; no element named "Send").

## 7. File-level change plan
| Path | Change |
|---|---|
| `codebase/packages/common/src/ag_common/models.py`, `codebase/backend/api/migrations/versions/0004_contracts.py` | schema |
| `codebase/backend/api/app/seed/{contracts.py,data/terms.json}`, `app/seed/run.py`, `routes/admin.py` | terms seed, reset |
| `codebase/backend/api/app/{services/contracts.py,services/notices.py,api/routes/contracts.py,api/routes/notices.py,schemas/contracts.py}` | routes |
| `codebase/agents/app/agents/blast_radius/{tools.py,obligations.py,cards.py,card.py,prompts.py}`, `skills/check-supplier-obligations/SKILL.md` | tools |
| `codebase/frontend/src/features/chat/components/cards/{ObligationsCard.tsx,NoticeDraftCard.tsx,CardRenderer.tsx}` | cards |
| `codebase/agents/evals/blast_radius_cases.jsonl` | g12–g14 |
| `codebase/docs/api-contracts.md` | routes and cards |

## 8. Steps
t15 (backend) ∥ t17 (UI against the contract) → t16 (ai) → t18 (QA: g12–g14, 3 runs) → fix round → MR.

## 9. Testing
Backend: topic lookup; below `min_score` → empty; notice idempotent; off-path supplier → 422; approve twice → 409;
seed idempotent. Agents: a paraphrased quote is dropped; off-path supplier refused (F7); "send" never calls a send
path (none exists). UI: fixtures; no element named "Send". Evals g12–g14 with the after-approval fixture, 3 runs.

## 10. Deployment and rollback
One migration (three tables, one FK); no infra change. Rollback: revert the MR; `downgrade` drops the three tables and
the FK.
