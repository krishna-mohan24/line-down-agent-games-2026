---
status: accepted
date: 2026-12-17
area: 6. Knowledge and memory
serves: s01, s03, s05, BR1–BR3, BR7, C2, C4, g13
---

# 006. Graph and clause knowledge

## Context
Knowledge Graphs is an assigned focus area: answers span supplier → supplier → part → vehicle at any tier depth. No graph
database is on the approved list; Cloud SQL is given. Obligations must quote exact clauses (C4) and say "no clause
covers this" otherwise (g13). Memory: chat history is the ADK session store; durable facts live in the `app` database.

## Options
### 1. Property graph in Postgres (nodes/edges) + recursive query; clause table with verbatim-quote check
- Good: One query walks any depth; approvals and provenance are rows; C4 is a code check
- Bad: Recursive queries need a depth cap and indexes; closure table is the scale path

### 2. Typed tables per relation; terms as built-in knowledge articles
- Good: Strong typing; reuses existing search
- Bad: Variable-depth joins get awkward; chunks cut across clauses, breaking clause numbers

### 3. BigQuery graph; whole terms in the prompt
- Good: Analytics scale; no retrieval
- Bad: Second data store with seconds of latency; tokens per question; doesn't scale to per-supplier contracts

## Decision
Chosen: **Property graph in Postgres + clause table with verbatim-quote verification**, decided by the user on 2026-12-17. Same as the Architect's recommendation.

## Consequences
- Graph: one recursive CTE (depth cap 6, cycle check) over confirmed `edges`; unapproved links live in `link_proposals` and can never reach a traversal (C2 by construction).
- Verdict (BR1) computed in SQL/Python: exposed if a path reaches the site; else "can't rule it out" if any company in the vehicle's supply tree has `upstream_known = false`; else "not exposed".
- Clauses: lookup by topic tags first, then pgvector search with `min_score` (empty = "no clause covers this"); every quote the model returns must be a verbatim (whitespace-normalized) substring of the stored clause, or the claim is dropped.
- Tasks: t02, t03, t15, t16
