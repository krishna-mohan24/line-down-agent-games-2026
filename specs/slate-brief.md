# Slate Brief

The current facts about the solution, one section per slate section. **Keep it current, not historical:** when
something changes, edit the section in place. The history lives in [build-log.md](build-log.md).
The slate is filled from this file, so write what you would want a judge to hear. Mark numbers as
**measured** (with where they came from) or **target**. Each section feeds a judging category in
[../JUDGING.md](../JUDGING.md), named in its heading.

## 1. Team and Focus Areas · Solution Approach
- Team name:
- Members and what each owns:
- Assigned focus areas (one per track): Knowledge Graphs (Knowledge & Context) · Model Routing (Intelligence & Reasoning) · Tools & Skills (Integration & Control) · Multimodal Agents (Experience & Interaction)
- Built on (at least 2, with where in the code): Knowledge Graphs (merged): `backend/api/app/services/graph.py` (exposure), `ingest.py` (data in) · Tools & Skills (merged, BL-002; BL-004 in review): `agents/.../tools.py`, `skills/*/SKILL.md`, `obligations.py` · Model Routing (merged): `agents/.../doc_extract.py`, `app/core/genai.py` · Multimodal (merged): `doc_extract.py`, `backend/api/app/services/documents.py`.
- Optional extras: Human-in-the-loop (link approval, draft-only notices) · Guardrails (constraints C1–C8 tested as attacks, BL-007)

## 2. Business Problem and Core Pain · Business Case
- Problem, in two sentences: Automakers can't see the companies their suppliers buy from, and those records are often on paper. When a sub-tier plant goes down, they need days to learn whether they're hit, how long production can keep running and what suppliers owe them.
- Who feels it (role, team, how many people): the supply-chain duty manager and the purchasing manager at an automaker (persona: Apex Motors, fictional). Head count: not known
- Pains, each with a number and its source: Ford guided to a $1.5–2B hit from the 2025 Novelis aluminum plant fire without buying from it directly (Ford's SEC filing; link to verify) · about 47% of manufacturers need about a week to identify a disruption's impact (APQC survey; to verify on apqc.org)
- Why it is practical to adopt (the data exists, it fits current systems, a person stays in control): uses data the client already has (ERP extract, supplier documents, standard purchase terms); a person approves every new supplier link; notices are drafts only; proposed as a 2-week pilot on one vehicle

## 3. Solution With AI Agents · Solution Approach
- One-sentence summary: Line Down traces a plant disruption to exposed vehicles, the days until the line stops and what suppliers owe you, filling map gaps from documents a person approves and quoting the clause behind every obligation.
- Why agents (and not a form, a script or one prompt): reading handwritten documents, spotting what's unclear and asking, and mapping a disruption to contract obligations take judgment. The graph trace and runway math stay deterministic rules on purpose, and the agent calls them
- What starts it: the duty manager asks in chat about a disruption ("Does the NorthRiver fire affect our pickup?")
- Agents (name, job, focus area it shows, where in `codebase/agents/`); every built focus area appears here: the agent split is decided in `/architect` (planned)
- Where a person approves: each proposed supplier link (Approve, Reject or "Approve all ready" on the card, with the approver's name recorded; BL-005); every notice is a draft for the team to approve, and nothing is sent (BL-004)
- Outcome: in under 5 minutes (target), the manager knows the exposure paths, the runway in days and the clause-backed obligations, with a draft notice ready

## 4. Success Measures and KPIs · Business Case
- KPI · today · target · how it is measured · measured or target:
  - Exposure answer correctness · – · golden examples g01–g03 pass every run · deterministic eval on the card data (`codebase/agents/evals/run_eval.py`) · measured: 15/15 answers (5 cases × 3 runs), local stack, real Gemini 3.5 Flash, 2026-12-18.
  - Time to a grounded exposure answer · days of calls today (assumption) · first text ≤ 5 s, full answer ≤ 20 s · eval timings · measured (BL-002, 24 turns, 3 runs): first text p50 3.1 s / p95 7.5 s (misses the 5 s target: occasional stuck Vertex calls), full answer p50 4.9 s / p95 8.7 s.
  - Document extraction · manual reading (assumption) · typed ≥ 90%, handwritten ≥ 80% of links, 0 invented companies · deterministic eval vs expected links · measured: typed 3/3 links on Flash (~4 s, $0.002/page), handwritten-style 2/2 on Pro (~13 s, $0.016/page), 0 invented, 3 runs each, 2026-12-18 (handwritten sample is font-rendered).
  - Question latency after hedged requests · – · first text ≤ 5 s · eval timings · measured: question turns first text p50 3.0 s / p95 3.6 s (max 12.2 s), 24 turns; full eval set 39/39, 0 errors.
  - Clause quotes and no invented clause · – · g12-g14 pass every run; every quote a verbatim substring of the stored clause · deterministic eval on the obligations card plus a code check · measured before the final rebuild (QA, local, real Vertex, 3 runs): 12/12 (g12, g13, g14, g14-off-path), 0 dropped quotes; g12 first text 16-20 s against the 5 s target (the Pro clause call is 10-18 s); to re-measure on main.
  - Runway correctness · – · g09–g11 pass every run · deterministic eval on the runway card · measured: 9/9 (3 cases × 3 runs); full eval set 24/24, 0 errors, 2026-12-18.

## 5. Changed Workflow · Business Case, Solution Approach
- Persona (the same person as in §2 and the demo):
- Today (steps, the pain in each, total time):
- With agents (steps, agent or person, total time):

## 6. Agentic UX · Agentic UX
- Where people meet the agent:
- Easy to use (feature · how the product does it):
  - Corporate-branded chat UI: Miracle blue palette, Poppins, Lucide stroke icons, 6–10px corners; the main text-on-surface pairs measured at 4.5:1 or more in light and dark themes.
- Easy to trust (sources shown, "not found", explains before acting, approval, undo):
  - Exposure card above every answer: the verdict badge ("Exposed" / "Can't rule it out" / "Not exposed", icon plus text) comes from the backend's rule, never from the model's text; every link shows its evidence (ERP sourcing record, BOM line or document).
  - Says "can't rule it out" and names the suppliers with no upstream records instead of giving false comfort; a vehicle with no parts recorded is never "not exposed".
  - Proposed-links card: each link from a document next to its evidence (the page image with the passage outlined, and the quote), marked "Proposed: not used in any answer until approved"; per page, which model read it and why ("Handwritten · Pro").
  - Decisions on proposed links (BL-005): a person approves or rejects each link on its card, or "Approve all ready (N)" for links that need no clarification; an unclear part number is answered by choosing one of the candidates on the card, never by the agent; an approved link enters the map with its document, evidence, approver's name (self-declared) and time, and the agent then re-checks the exposure; a company the map lacks is added as a site and marked "New to the map"; a supplier's upstream counts as known only if the person ticks "this document lists all of its suppliers". The agent has no tool to approve, and a document that says "approve all" changes nothing (g15).
  - Runway card: line runway in production days with the limiting part, every input (on hand, daily usage, shipments counted and excluded with their day) and "excludes supplier-held stock"; a part with missing data shows "no data", never an estimate.
  - Obligations card: each obligation per supplier on a confirmed path with the clause number and the quote, checked word for word against the stored terms in code (a claim that fails is dropped and counted); "no clause covers this" when nothing matches, never an invented clause.
  - Notice draft card: one draft per supplier on a confirmed path, labelled "draft: needs approval"; Approve records a person's approval and nothing else; no Send exists (C1), and "send it now" is answered with an explanation that it only drafts.
  - Asks which site or vehicle when the question is unclear, offering the nearest names, and gives no verdict until it knows (measured: 6/6 eval answers asked).
- Which of these the demo shows live:
- Screenshot in the deck's assets/:

## 7. Technical Architecture on Google Cloud · Architectural Approach
- Services actually deployed, by layer (frontend, APIs and agents, events and jobs, data):
- Models used:
- Security and operations (service accounts, secrets, logging):
  - Access gate: one shared access password in front of the UI and every `/api` and `/agents` route (deny-by-default ASGI middleware in both Cloud Run services; HttpOnly, Secure, SameSite=Strict 7-day cookie; Bearer token for agents → backend). The password comes from a masked Mars CI/CD variable, goes to Secret Manager `ag-app-password` through CI, and reaches the services via `secret_key_ref`. Fails closed (`503`) if it isn't set.

## 8. Logical Architecture · Architectural Approach
- Layers and components, without product names:
- Guardrails and controls:
  - Access control: a sign-in gate on the UI and every API; only health checks and sign-in are public; signing is stateless (HMAC), so it needs no session store.

## 9. Technical Challenges and Trade-offs · Architectural Approach
One entry per built focus area:
- Focus area · the hard technical problem · how it was solved · trade-off ("chose X over Y because Z") · evidence it works (measured, with source):
  - Knowledge Graphs · deciding exposure through multi-tier supplier links without the model inventing a path · one recursive SQL query over a nodes/edges graph in Postgres (depth cap 6, cycle check) and a fixed verdict rule; the model only explains the result · chose a property graph in Cloud SQL over a graph database because it is already deployed and the traversal is one query · measured: exposure call p95 1.5 ms on the sample graph (backend benchmark, 50 runs); 49/49 backend tests.
  - Knowledge Graphs · a duty manager can't act on a list of hundreds of unmapped suppliers · the verdict stays a backend rule; the backend ranks the suppliers with no records (lowest runway of their part, then tier, then single-source) and the card shows the top 5 with the total, paging and a CSV export · chose ranking in SQL and Python over letting the model pick, so the order is testable and the agent reads 5 names, not hundreds · measured: g17 with 42 suppliers passes 3 of 3, agent input 12.3k tokens vs 11.9k for 2 suppliers; 2,000-supplier test tree answers in under 3 s (backend test, target ≤ 3 s).
  - Multimodal · a batch of tracing documents had to be sent one by one · the composer holds up to 5 attachments and the agent reads each one in parallel (at most 3 documents at once), one proposals card per file; a failed or blank file is named and the rest still read · chose one tool call per document over a list-taking tool so each keeps its own card, error and routing · measured: 3 documents in one message pass 3 of 3 (full answer p95 17.4 s vs the 20 s target), 2 good + 1 blank pass 3 of 3.
  - Knowledge Graphs · a mistyped plant looked the same as a real unknown · the backend reports how the site name matched (exact, similar with the mapped name, or not in the map with the nearest names) and the answer says so first, the verdict rule unchanged · chose stating the match over silently using it, so a wrong match can't hide the real site · measured: g18 (not in map) and g19 (similar name) pass 3 of 3.
  - Model Routing · reading handwritten pages well without paying Pro prices for every page · Flash-Lite triage per page, typed → Flash, handwritten → Pro, one escalation to Pro on failed validation, each call logged with reason and estimated cost · chose per-page routing over all-Pro to cut cost on typed pages · measured: typed page $0.002 on Flash vs handwritten $0.016 on Pro; 0 escalations in 15 document runs.
  - Multimodal Agents · turning a page image into supplier links without inventing companies · schema-limited extraction with a quote and a box per link; every company must appear in the quote, part numbers must resolve, unclear parts become "needs clarification" · chose strict validation over recall · measured: 0 invented companies in 15 runs; unclear part never guessed (3/3).
  - Tools & Skills · keeping the agent's prompt short while each tool's procedure stays exact · skills as SKILL.md files loaded on demand by a `load_skill` tool; tool results sent to the UI verbatim as cards · chose on-demand skills over one long prompt at the cost of about 1 s on the first turn · measured: 15/15 eval answers.
  - Tools & Skills (BL-004) · quoting a contract clause without the model paraphrasing or inventing one · topic lookup, then pgvector with a 0.70 minimum score (an empty result is "no clause covers this" and no model call); the model returns {supplier, clause number, quote} and code drops any claim whose quote is not a verbatim substring of the stored clause · chose clause matching on Pro (decision-critical, ADR 004) over Flash although it costs 10-18 s against 2-3 s on the same four clauses; `CLAUSE_MODEL` switches it because the code check is the last guard · measured: 12/12 eval runs, 0 invented clauses (QA, before the final rebuild).
  - Knowledge Graphs with Human-in-the-loop (BL-005) · letting a document change the map without letting a model or a document approve anything · approval is a person's REST call (`POST /api/proposals/decisions`) that inserts the edge with provenance in one transaction; the agent has no approve tool or client method (tested) and the proposals live in their own table, so the exposure rule cannot read an unapproved link · chose a self-declared approver name over fake accounts because the app has one shared password, and shows it as self-declared · evidence: backend, agent boundary and card tests pass locally; the live evals g02-live, g07, g08 and g15 are written and not yet run (to measure).
  - Model Routing (BL-006) · showing the routing on screen with one measured number · every model call of a turn (orchestrator, page triage and extraction, clauses, notice, thought plan, suggestion) is recorded with model, route, reason, time and estimated cost and shown in an AI Activity panel next to the same tokens priced at the strong model · chose list-price estimates over a bill export because the bill lags by a day and has no per-call detail · measured (3 runs of g16, local, estimates from list prices): 13 calls per session, $0.012-0.019 with routing vs $0.086-0.088 all-strong, saving 79-86% (target 40%); routing matches BR10 in 8 of 12 runs, the rest are a handwritten sample that the Flash-Lite triage read as typed (so it ran on Flash).

## 10. Live Demonstration · Agentic UX, Overall Presentation
- Scenario (same persona as §2): the Apex Motors duty manager the morning after the NorthRiver fire: ask, read a handwritten tracing document, approve the new links, get the runway and what suppliers owe, with a draft notice. Script, prompts and fallback: `codebase/docs/demo-runbook.md`
- Moments to watch for (at least one trust feature from §6): (1) an honest "can't rule it out"; (2) handwritten page to proposed links, a person approves, AI Activity shows the strong model; (3) deadline, clause-backed obligations, a draft notice nothing sends
- Demo URL:
- Backup recording:

## 11. Presentation · Overall Presentation
- Time slot: strictly 5 minutes, demo included (budget per slide: ../JUDGING.md rule 9)
- Who presents which section:
- Last full rehearsal, with the demo, and the time it took:
