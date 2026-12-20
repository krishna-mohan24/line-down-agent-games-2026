# Vision · Line Down

> See your exposure, your runway and your leverage before the line stops.

<!-- Written from the approved product spec (factory/product.md v1.0, approved by the team 2026-12-17).
     Judges score Business Case, Solution Approach, Architectural Approach, Agentic UX and Overall Presentation (JUDGING.md).
     Label every unverified statement "(assumption)". Numbers are "measured" (with source) or "target". -->

**Replaces the Help Desk demo:** Line Down replaces the original Help Desk agent as the team's solution (BL-001 onward).

## End Goal
When a supplier's plant goes down, Line Down helps an automaker's duty manager answer three questions in minutes,
not days: which vehicles are exposed, how long until production stops, and what the suppliers owe them. It traces
the links from the disrupted plant to parts and vehicles, fills in missing links from supplier documents (typed or
handwritten) that a person approves, and quotes the client's own purchase terms behind every obligation.

## Users and Their Pain
| User (role) | Task today | Pain | Evidence or number |
|---|---|---|---|
| Supply-chain duty manager (Apex Motors, fictional) | The morning after a disruption: find out if we're hit, how long we have and what to demand | Phone calls, spreadsheets and a slow contract search; links to the suppliers' own suppliers are unknown or on paper | About 47% of manufacturers need about a week to identify a disruption's impact, and 23% a month or longer (APQC supply-chain survey, about 2,500 B2B manufacturers; **to verify on apqc.org before the slide**) |
| Purchasing / supplier manager | Send correct, clause-backed notices to affected suppliers | Notices are written by hand from the contract terms; rights and deadlines are easy to miss (assumption) | None yet |

In the demo, the duty manager plays both roles (one persona, JUDGING rule 7).

## Business Problems
Automakers know their direct (tier-1) suppliers, but not the companies those suppliers buy from. The records linking
them sit outside the automaker, sometimes on scanned or handwritten paperwork. In 2025, Ford did not buy from Novelis's
fire-hit aluminum plant directly, yet guided to a $1.5–2B hit from the disruption (Ford's SEC filing; link to verify).
The three questions connect into one story: **exposure** (does this hit us?) → **deadline** (how long do we have?) →
**leverage** (what can we demand from suppliers today?). Risk vendors (Exiger, Resilinc, Altana) already map suppliers
from outside data. They don't read a client's own confidential contracts, and Exiger's own advice is to review
those clauses by hand (link to verify). That last step is where Line Down stands apart.

## Success Measures
| KPI | Today | Target | How it is measured | Measured or target |
|---|---|---|---|---|
| Time to know exposure, deadline and what's owed | About 1 week for 47% of manufacturers (APQC, to verify) | Under 5 minutes | Stopwatch on the demo scenario run | Today: published survey · target |
| Golden examples passing (g01–g16) | — | ≥ 14 of 16 in each of 3 runs; the 4 attack cases always pass | Eval runner (BL-007) | Target |
| Claims backed by evidence or a quoted clause | — | 100% | Golden examples g02, g12 | Target |
| Routing cost compared with sending everything to the strong model | — | At least 40% cheaper | AI Activity totals (BL-006) | Target |
| p95 latency of a full answer | — | ≤ 20 s (first text ≤ 5 s) | Eval runner | Target |
| p95 time to propose links from one page | — | ≤ 30 s typed, ≤ 60 s handwritten | Eval runner | Target |
| Cost per task | — | ≤ $0.05 per question, ≤ $0.10 per page | AI Activity cost estimates | Target |

## Focus Areas
| Track | Assigned area | Built on? | Where it shows up (backlog item, acceptance criterion) |
|---|---|---|---|
| Knowledge & Context | Knowledge Graphs | Yes | The plant → supplier → part → vehicle trace: BL-001 AC1–AC3; approved links extend the map with their source: BL-005 AC2 |
| Intelligence & Reasoning | Model Routing | Yes | Typed pages go to a fast model, handwritten and decision-critical steps to a strong one: BL-003 AC5; shown with reason, time and cost: BL-006 AC1–AC3 |
| Integration & Control | Tools & Skills | Yes | ERP lookups for the runway: BL-002 AC1–AC4; contract clause lookup and notice drafting: BL-004 AC1–AC4 |
| Experience & Interaction | Multimodal Agents | Yes | Reading a typed or handwritten tracing document and showing each proposed link next to its evidence: BL-003 AC1–AC4 |

Optional extra areas: Human-in-the-loop (link approval, BL-005; notice is draft-only, BL-004) and Guardrails
(constraints C1–C8 tested as attacks, BL-007).

## Agentic UX
- **Where people meet the agent:** the chat UI. The duty manager asks in plain language and uploads a supplier document into the chat.
- **Easy to use:** one question starts each check; answers stream with step progress; the clarifying question shows the candidates to pick from; AI Activity is one click away.
- **Easy to trust:**
  - It says "can't rule it out" instead of "not exposed" when records are missing (BR1, C3).
  - Every path and link shows its evidence, and every obligation quotes its clause (C4).
  - Every number shows its inputs, and the runway says supplier stock isn't counted (C5).
  - It asks instead of guessing an unclear part number (C6).
  - A person approves each new link, and can reject one (C2).
  - Notices are drafts only, and nothing is sent (C1).
  - Instructions inside uploaded documents are ignored (C7).

## Demo Scenario
Persona: the Apex Motors duty manager, the morning after a fire at the NorthRiver aluminum plant (fictional). Live demo: 1:30, 3 moments.
1. **"Can't rule it out"** (~20 s). "Does the NorthRiver fire affect our pickup?" There's no confirmed link, but Brightline and Corvan have no upstream records. *(Knowledge Graphs; trust)*
2. **Wow: the handwritten document becomes the map** (~40 s). They upload Brightline's handwritten tracing document. Proposed links appear beside their evidence; the agent asks about one unclear part number; the manager answers and approves. NorthRiver wasn't on the map a minute ago. A glance at AI Activity shows handwritten → strong model, with the reason and cost. *(Multimodal, Model Routing, human approval)*
3. **Deadline and what's owed** (~30 s). They ask again: two paths, about 6 days left (inputs shown, supplier stock excluded), $210M/week counted once. "What do our suppliers owe us?" brings back four obligations with quoted clauses and a draft notice awaiting approval. Nothing is sent. *(Tools & Skills)*

Fallbacks: a typed version of the document if handwriting fails live; the backup recording if the app stalls for more than 10 s.
All company names and figures are **sample data**, except the Novelis fire and Ford's filing.

## Constraints
- Platform: Google Cloud per `AGENTS.md` → "Technology" (Cloud Run, Cloud SQL with pgvector, Gemini on Vertex AI)
- Frontend: React + Vite chat UI (given)
- Backend: Python + FastAPI ; agent framework: Google ADK, one orchestrator agent with tools; Cloud SQL Postgres holds the supplier graph (recursive queries), contract clauses (pgvector) and the AI Activity log; private Cloud Storage bucket for documents (decided by the team, 2026-12-18; `factory/adr/` 001–015)
- Data sources and access: fictional sample data only. Apex Motors supplier map, ERP extract (on hand, in transit, build rate), standard purchase terms modeled on published supplier terms (NN Inc.'s; not presented as theirs), one typed and one handwritten tracing document, and one with an unclear part number
- The shared-password sign-in stays on for every route
- Time: one day (5 build hours); deploys to the dev environment only; 5-minute presentation including a 1:30 demo

## Out of Scope
- Sending notices or contacting suppliers (draft only, by design)
- Live ERP integration; changing ERP data or contract text
- Monitoring news or external feeds to detect disruptions
- Backup-supplier check (a "could": only if wave-03 finishes early)
- Legal advice beyond quoting the client's own clauses

## Assumptions and Open Questions
- APQC baseline figures come from search results; the team verifies the wording on apqc.org before it goes on a slide.
- Exact source links for Ford's SEC filing, Exiger's guidance and NN Inc.'s terms still to be added and checked.
- ~~How model routing decides~~ **Decided:** Flash-Lite triage per page, typed → Flash, handwritten → Pro, one escalation to Pro on failed validation; clause matching on Pro (ADR 004, confirmed by the team 2026-12-18).
- The sample documents (typed, handwritten, unclear part number) must be prepared, and Gemini's extraction tested on them before Dec 18 (decisions.md D3).
- Purchasing manager's pain is an assumption (no source).

## Wave Overview
| Wave | Goal | Backlog items |
|---|---|---|
| wave-01 | Thin path deployed to dev: chat → agent → seeded supplier map and ERP data | BL-001, BL-002 |
| wave-02 | The two new inputs: supplier documents (multimodal) and contracts | BL-003, BL-004 |
| wave-03 | Close the loop (approval, routing screen), then the evals and the demo | BL-005, BL-006, BL-007, BL-008 |

**Cut order if the build runs behind** (confirmed): (1) BL-003 shows evidence as a quoted snippet with the page, not a
highlighted region; (2) BL-006 estimates the all-strong comparison from list prices instead of re-running it;
(3) BL-004's notice draft becomes a "should".
**Sequencing:** start BL-005 as soon as BL-003 merges, without waiting for BL-004, so the demo's wow is done first.
