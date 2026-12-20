<div align="center">

# 🏭 Line Down

### See your exposure, your runway and your leverage *before* the line stops.

An agentic AI copilot for automotive supply-chain disruptions, built solo in **8 hours** at **The Agent Games 2026** hackathon.

![Google Cloud](https://img.shields.io/badge/Google_Cloud-Cloud_Run-4285F4?logo=googlecloud&logoColor=white)
![Gemini](https://img.shields.io/badge/Vertex_AI-Gemini_Flash_·_Pro-8E75B2?logo=googlegemini&logoColor=white)
![Google ADK](https://img.shields.io/badge/Agents-Google_ADK-34A853)
![Python](https://img.shields.io/badge/Python-FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React_19-Vite_·_TypeScript-61DAFB?logo=react&logoColor=black)
![Postgres](https://img.shields.io/badge/Cloud_SQL-PostgreSQL_+_pgvector-336791?logo=postgresql&logoColor=white)
![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC?logo=terraform&logoColor=white)
![Built in](https://img.shields.io/badge/built_in-8_hours-orange)
![Tests](https://img.shields.io/badge/tests-~300_automated-brightgreen)

</div>

---

## 🏆 The hackathon

**The Agent Games 2026** was a one-day hackathon: design, build and deploy a working
**agentic AI product on Google Cloud**, then present it to judges. I entered as a **solo team of one** and built Line Down
in **8 hours**, with AI coding agents as my pair programmers. Entries were scored on five things:

| Business Case | Solution Approach | Architectural Approach | Agentic UX | Overall Presentation |
|:---:|:---:|:---:|:---:|:---:|

The rules were strict. The product had to be deployed with Terraform through CI/CD, use Google-hosted models only,
sit behind an access gate, and be **built with AI coding agents in a spec-driven workflow**: vision → backlog →
plan → code, with every decision written to a build log.

## 💥 The problem

When a supplier's plant goes down (a fire, a flood, a strike), an automaker's duty manager has to answer three
questions fast:

1. **Exposure:** *Does this hit us?* Which parts and vehicles depend on that plant, even through suppliers we don't buy from directly?
2. **Runway:** *How long do we have?* How many days until the line stops, and how much revenue is at stake?
3. **Leverage:** *What can we demand today?* What do the affected suppliers owe us under our own purchase terms?

Today this takes phone calls, spreadsheets and slow contract searches. Industry surveys suggest that about half of
manufacturers need **around a week** to understand a disruption's impact. The links to the suppliers' own suppliers
are often unknown, or exist only on scanned or handwritten paperwork.

**Line Down answers all three in minutes**, with evidence behind every claim.

## ✨ What I built

| # | Feature | What it does |
|---|---|---|
| BL-001 | **Exposure with evidence** | Traces a disrupted site through the supplier graph (recursive SQL) to parts and vehicles, and gives an honest answer with its evidence path. It never guesses. |
| BL-002 | **Runway and revenue at risk** | Days until the line stops and the revenue at stake, computed from ERP stock, in-transit and build rates, with the inputs shown. |
| BL-003 | **Document → proposed links** | Upload a supplier tracing document (typed PDF *or a handwritten note*). Gemini extracts the supplier links it implies, each next to the evidence it came from. |
| BL-004 | **Supplier obligations and draft notices** | Finds what each affected supplier owes, **quotes the exact clause** from the client's purchase terms (pgvector retrieval plus a verbatim-quote check), and drafts a notice to approve. |
| BL-005 | **Clarify and approve** | The agent asks when something is unclear. A person approves each link before it enters the supplier map, and every link keeps its source. |
| BL-006 | **AI Activity screen** | Every model call with its model, routing reason, latency and cost, compared with an "always use the strong model" baseline. |
| BL-008 | **Demo path** | A scripted 3-moment demo with a runbook and a prep script. |
| BL-009 | **Unmapped supplier shortlist** | A ranked list of suppliers with no records, with totals, paging and CSV export. |
| BL-010 | **Honest "not in the map"** | Says clearly when a site isn't in the supplier graph instead of inventing an answer. |
| BL-011 | **Multi-document upload** | Attach up to 5 supplier documents in one message, with one proposals card each. |
| BL-012 | **Neutral avatar** | UX polish in the header. |

### Trust features that run through the whole product

- 🔍 **Evidence or it didn't happen.** Every claim links to a graph path, an ERP row or a quoted clause.
- 🙋 **Human in the loop.** Nothing enters the supplier map and no notice goes out without a person's approval. The app has no send path at all.
- 🛡️ **Guardrails.** Uploaded documents are treated as untrusted (prompt-injection eval cases included), model output is schema-validated, and loops and tokens are capped.
- 🔐 **Deny-by-default access gate** on the UI and every API, with Bearer tokens between services.

## 🧠 Architecture

```mermaid
flowchart LR
  user([Duty manager]) -->|chat, uploads, approvals| ui[React + Vite UI<br/>Cloud Storage + HTTPS LB]
  ui -->|SSE stream| ag[Agents service<br/>Google ADK on Cloud Run]
  ui -->|REST| api[Backend API<br/>FastAPI on Cloud Run]
  ag -->|tools over REST + Bearer| api
  ag -->|routed model calls| vx[(Vertex AI<br/>Gemini Flash-Lite · Flash · Pro)]
  api --> db[(Cloud SQL Postgres<br/>supplier graph · ERP · clauses + pgvector<br/>proposals · notices · model_calls)]
  api --> gcs[(Private GCS<br/>documents bucket)]
```

**One orchestrator agent with tools**, and **cost-aware model routing** inside them:

```mermaid
flowchart TD
  msg([user message + documents]) --> orch[Orchestrator · Gemini Flash]
  orch --> trace[graph_trace_exposure<br/>recursive CTE]
  orch --> run[erp_runway]
  orch --> ext[doc_extract_links]
  ext --> tri{triage per page<br/>Flash-Lite}
  tri -->|typed| flash[extract · Flash]
  tri -->|handwritten| pro[extract · Pro]
  flash -->|validation fails| pro
  orch --> obl[contract_obligations<br/>pgvector → Pro → verbatim-quote check]
  orch --> note[notice_draft]
  trace & run & ext & obl & note --> cards[[UI cards with evidence]]
```

The main design decisions are recorded as **18 Architecture Decision Records** in [`factory/adr/`](factory/adr/), for
example: one orchestrator vs. many agents, model routing with triage and escalation, domain data only through ingest
APIs, deterministic evals, and cost and latency budgets.

## 🧪 Quality

- **About 300 automated tests**: backend (pytest), agents (pytest) and frontend (Vitest), plus ruff, tsc, eslint and prettier.
- **Golden eval set** ([`codebase/agents/evals/`](codebase/agents/evals/)): real requests with expected outcomes, including handwritten documents and prompt-injection attacks, run after every prompt, tool or model change.
- **CI/CD**: preflight, validate, Terraform policy checks, test jobs, plan and a manual apply.

## 🛠️ How it was built: spec-driven, with AI coding agents

Development followed a disciplined, agent-assisted loop, and every step is in the repo:

```
vision (specs/vision.md) → backlog (specs/wave-NN/BL-NNN.md) → plan (*.plan.md) → code + tests → build log
```

- [`specs/`](specs/) has the vision, 4 waves of backlog items with their plans, and the full [build log](specs/build-log.md).
- [`factory/`](factory/) has the product spec, architecture and ADRs.
- [`AGENTS.md`](AGENTS.md) has the rules every AI coding agent followed in this repo: be candid, ask before deciding, report only what was verified, and never weaken the access gate.
- Work went one backlog item at a time on feature branches, with merge requests and CI.

## 🚀 Run it locally

You need Docker, the Google Cloud CLI (for Vertex AI credentials) and Python 3.9+.

```bash
cd codebase
gcloud auth application-default login
python3 scripts/dev.py doctor
python3 scripts/dev.py up        # first run creates codebase/.env: set GOOGLE_CLOUD_PROJECT, then run up again
```

Open http://localhost:5173 and sign in with the local access password from `codebase/.env`. See
[`codebase/README.md`](codebase/README.md) for details and [`codebase/infra/README.md`](codebase/infra/README.md) to
deploy to your own GCP project with Terraform.

> Domain data (supplier graph, ERP extract, purchase terms) is loaded through the ingest APIs from a client data pack
> that is not part of this repo. "Apex Motors" in tests and examples is a **fictional** demo client.

## 📁 Repository layout

```
├── codebase/
│   ├── frontend/   React 19 + Vite + TypeScript chat UI with evidence cards
│   ├── backend/    FastAPI + SQLAlchemy + Alembic + pgvector (Cloud Run)
│   ├── agents/     Google ADK orchestrator, tools, skills and evals (Cloud Run)
│   ├── jobs/       Cloud Run jobs and functions
│   ├── packages/   shared Python code
│   └── infra/      Terraform for the whole GCP project
├── factory/        product spec, architecture and 18 ADRs
├── specs/          vision, backlog waves, plans and build log
└── AGENTS.md       rules for the AI coding agents
```

## 👤 About me

I'm **Krishna Mohan Rallabandi** ([@krishna-mohan24](https://github.com/krishna-mohan24)), and I built Line Down
solo in 8 hours, from the idea through to deployment. The project brought together the technical areas I work in:

| Area | What it meant in Line Down |
|---|---|
| 🤖 **Agentic AI engineering** | Google ADK orchestrator and tool design, cost-aware Gemini model routing, RAG with pgvector, human-in-the-loop approvals, prompt-injection guardrails |
| 🧪 **AI quality and evals** | Golden eval sets, deterministic checks, measured results instead of adjectives |
| 🧱 **Full-stack development** | FastAPI services, Postgres data modeling and migrations, React + TypeScript UI with streaming (SSE) |
| ☁️ **Cloud and DevOps on GCP** | Cloud Run, Cloud SQL, GCS, an HTTPS load balancer, Terraform, CI/CD pipelines, least-privilege IAM |
| 📐 **Spec-driven development with AI coding agents** | Vision → backlog → plan → code, ADRs, and build logs that keep humans in charge of the decisions |

## 🙏 Credits

Built solo by [@krishna-mohan24](https://github.com/krishna-mohan24) at **The Agent Games 2026**, hosted by Miracle Labs (Miracle Software Systems, Inc.).
Line Down's product, agents, features, specs and decisions are my own work, built with AI coding agents.
