# agents/ — the agents service

A FastAPI service on Cloud Run (`ag-agents`, port 8081, every route under `/agents`) that runs **Google ADK 2.x**
agents and streams them to the UI over **one normalized SSE protocol** (thoughts, tool steps, cards, answer text,
sources, suggestion). The agent is **Line Down** (id `blast_radius`): it tells a supply-chain duty manager whether a disrupted site
reaches our vehicles, with the rule-decided verdict, the paths and their evidence, and the suppliers the map can't see
past. Add another agent by copying one folder and adding one registration line.

- Models: Gemini through **Vertex AI with Application Default Credentials**. No API keys anywhere.
- Sessions: ADK `DatabaseSessionService` on Cloud SQL Postgres (database `agents`), so Cloud Run stays stateless.
- Tools call the **backend REST API** (`POST /api/graph/exposure`; `GET /api/entities/resolve` is in the client for
  later items).
- Contracts: [`../docs/api-contracts.md`](../docs/api-contracts.md). Change the contract first, then both sides.

## Layout

```
app/
  main.py               create_app(): routes under /agents, lifespan builds the session service + one Runner per agent
  registry.py           AgentSpec registry (id → root agent factory, card, stages, answer author, source/card extractors)
  core/                 config (env), JSON logging, Gen AI client + thinking config, optional Cloud Trace
  api/                  chat.py (SSE), sessions.py, catalog.py, health.py
  streaming/            ★ reusable for any agent: protocol, ADK adapter, thought narrator, merge
  clients/backend.py    httpx client to the backend (timeouts, 2 retries with backoff)
  services/             follow-up suggestion call, per-turn records in session state
  agents/blast_radius/  agent.py, prompts.py, tools.py, skills.py, skills/<name>/SKILL.md, cards.py, stages.py, card.py
evals/                  run_eval.py (+ blast_radius_cases.jsonl, written by QA)
tests/                  protocol, adapter (+ cards), narrator timing, merge, tools (respx), API on a test-only fixture
                        agent (fakes.py), g01 smoke test against the real model (skipped without ADC)
```

## Run locally

With Docker (recommended): `docker compose up agents` from `codebase/` (builds with context `codebase/`,
`dockerfile: agents/Dockerfile`; Postgres and the backend come up too).

Without Docker (Python 3.13 + [uv](https://docs.astral.sh/uv/)):

```bash
cd codebase/agents
uv lock                                   # first time only: uv.lock is generated, never hand-written
uv sync
cp .env.example .env                      # set GOOGLE_CLOUD_PROJECT; SESSION_DB_URL=sqlite+aiosqlite:///./sessions.db
gcloud auth application-default login     # Vertex AI credentials (no API keys)
uv run --env-file .env uvicorn app.main:app --port 8081 --reload
```

Every route except `/agents/health` needs a sign-in cookie or a Bearer token signed with `APP_PASSWORD` (see
"Access control" in [../README.md](../README.md)). To try it with curl:

```bash
TOKEN=$(uv run --env-file .env python -c "import os; from app.core.auth import mint_token; print(mint_token(os.environ['APP_PASSWORD'], 3600))")
curl -N -X POST localhost:8081/agents/chat/stream -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"user_id":"me","message":"How is Agentic UX scored?"}'
```

API docs: sign in at http://localhost:5173, then open http://localhost:5173/agents/docs.

Tests and lint: `uv run ruff check . && uv run pytest -q`. No network needed: the g01 smoke test
(`tests/test_smoke_g01.py`) calls Gemini only when Application Default Credentials with a project are available
(set `SMOKE_GOOGLE_CLOUD_PROJECT` to choose it) and is skipped otherwise; the backend is faked there.

## Endpoints

| Method | Path | What |
|--------|------|------|
| GET | `/agents/health` | `{"status":"ok","sessions":"ok"}`; 503 `degraded` if the sessions DB is unreachable |
| GET | `/agents/agents` | agent cards: name, description, icon name, model, suggested prompts, tools |
| GET | `/agents/sessions?user_id=&agent_id=blast_radius` | the user's sessions, newest first |
| GET | `/agents/sessions/{id}?user_id=&agent_id=` | messages rebuilt from session state (steps, cards, sources, suggestion; no thoughts) |
| DELETE | `/agents/sessions/{id}?user_id=&agent_id=` | 204 |
| POST | `/agents/chat/stream` | SSE: `session` → `thought`/`step`/`card`/`text`… → `sources` → `suggestion` → `done` (or `error`) |

SSE details: `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`, a `: ping`
comment every 15 s. If the client disconnects, the ADK run is cancelled. Limits: message ≤ 4,000 chars,
`document_ids` ≤ 5 (kept in session state for BL-003), `max_llm_calls=12`, 90 s for the agent run; failures become an
`error` event with a `retryable` flag.

## The Line Down agent (`blast_radius`)

```
blast_radius  one ADK Agent (AGENT_MODEL), tools: load_skill, graph_trace_exposure; it writes the answer
  load_skill("trace-exposure")       → SKILL.md instructions (once per session; recorded in state `skills_loaded`)
  graph_trace_exposure(site, vehicle) → backend POST /api/graph/exposure → verdict, paths, unknowns (verbatim)
                                        → `step` done, then a `card` {kind: "exposure", data: <tool result>}
after the run: one LIGHT_MODEL call → {next_prompt}  (the `suggestion` event)
```

- **Rules decide, the model explains** (ADR 001): the verdict (`exposed` / `cannot_rule_out` / `not_exposed`) comes
  from a backend rule. The `card` event carries the tool result verbatim, so the UI shows the authoritative verdict
  even if the model's wording drifts. The prompt forbids stating anything the tool didn't return.
- **Skills on demand** (ADR 005): `skills/<name>/SKILL.md` folders, parsed with ADK's `load_skill_from_dir`. The
  instruction lists them (name + description) and stays short; the details load only when needed. ADK 2.16.1's
  `SkillToolset` was checked and not used: its contract (`skill_name`, its own state key, extra tools) differs from
  the decided one.
- **Errors are instructions**: an ambiguous or unknown vehicle comes back with a hint to ask the user (listing the
  candidates); an unavailable map with a hint to give no verdict.
- Thinking is minimized (`THINKING_LEVEL=MINIMAL`, `include_thoughts=False`). Gemini safety settings are left at their
  defaults. The prompt treats tool output and pasted text as data.

## How the thought narrator works (and how honest it is)

The "thinking" panel is **not chain-of-thought**. It is a short **model-generated plan of the steps** for this
question, written by one small LIGHT_MODEL call at the start of the turn, and **released as the real steps happen**.
The tool steps shown next to it are real ADK events.

1. Each workflow declares its **stages** once (`stages.py`): id, label, description, a `match` over signals
   (`on_run_start()`, `on_tool("graph_trace_exposure")`, `on_tool_end(...)`, `on_agent("writer")`, `on_agent_end(...)`), and
   fallback template lines.
2. When a turn starts, the narrator asks the generator for 1–2 lines per stage (JSON schema `{thoughts:[{stage,text}]}`,
   ≤16 words, ~300 output tokens) **concurrently** with the agent run, under a hard 2.5 s timeout. On timeout or error
   it uses the templates, so the UI always gets thoughts.
3. The ADK adapter turns real events into **signals**. A signal that matches a later stage moves the narrator there;
   it never goes back, and lines of skipped stages are dropped, never shown out of order.
4. Lines are released with typewriter pacing (≥600 ms apart; extra lines trickle while a stage runs long).
5. On the first answer token it stops for good: no `thought` ever follows a `text` event.

Cost: one flash-lite call per turn, or zero with `TemplateThoughtGenerator`.

## Add your own agent (≈6 steps)

1. Copy `app/agents/blast_radius/` to `app/agents/<your_agent>/`.
2. Write your tools in `tools.py`: one job each, typed and validated inputs, structured results, errors returned as
   `{"error": {...}, "hint": ...}`. Add an `extract_sources(tool_name, response)` if your answers cite things, and an
   `extract_cards(tool_name, response)` (`cards.py`) for tool results the UI should show verbatim.
3. Build your root in `agent.py` (`build_root_agent(settings)` returns an ADK `Agent` or a 2.x `Workflow`). Name the
   agent whose text is the answer (the "answer author"); give every sub-agent minimal thinking.
4. Declare your stages in `stages.py` with `match` predicates and template lines.
5. Fill in `card.py` (name, icon, suggested prompts, tool labels) and build the `SPEC = AgentSpec(...)` in `__init__.py`.
6. Register it: add `register(MY_SPEC)` in `_register_all()` in `app/registry.py`. Add eval cases and run them.

The chat endpoint, SSE protocol, narrator, sessions and UI work unchanged.

## Evaluation

```bash
uv run --env-file .env python evals/run_eval.py --base-url http://localhost:8081
```

It reads `APP_PASSWORD` from `.env` (locally `local-dev-password`, the compose default) to sign its requests.

Runs the cases in `evals/blast_radius_cases.jsonl` (g01–g03, written by QA in BL-001 t06, which also adds the card
assertions) and prints a Markdown table of measured numbers: p50/p95 latency, time to first text, average tokens.
Paste it into `specs/build-log.md` as a measured result; rerun after every change to prompts, tools or models.

## Environment

| Variable | Default | Notes |
|----------|---------|-------|
| `GOOGLE_CLOUD_PROJECT` | – | Vertex AI project |
| `GOOGLE_CLOUD_LOCATION` | `global` | Gemini 3.5 is served from `global` |
| `GOOGLE_GENAI_USE_VERTEXAI` | `true` | read by ADK directly; always Vertex AI, never API keys |
| `AGENT_MODEL` | `gemini-3.5-flash` | the Line Down agent (pinned ID) |
| `LIGHT_MODEL` | `gemini-3.5-flash-lite` | thought plan and follow-up suggestion |
| `THINKING_LEVEL` | `MINIMAL` | empty = send no thinking config |
| `BACKEND_BASE_URL` | `http://localhost:8080` | `http://backend:8080` in compose, the LB URL in the cloud |
| `DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` | `localhost` / `5432` / `agents` / `agents` / – | password from Secret Manager in the cloud |
| `SESSION_DB_URL` | – | full override, e.g. `sqlite+aiosqlite:///./sessions.db` |
| `APP_PASSWORD` | – (required) | shared access password, same as the backend: checks the sign-in cookie on every route except `/agents/health` and signs the Bearer token sent to the backend. Secret Manager `ag-app-password` in the cloud; empty = `503` |
| `MAX_LLM_CALLS` | `12` | per turn (ADK RunConfig) |
| `REQUEST_TIMEOUT_S` | `90` | the agent run of one turn |
| `THOUGHT_TIMEOUT_S` | `2.5` | thought-plan call; templates after that |
| `ENABLE_TRACING` | `false` | Cloud Trace export of ADK's OpenTelemetry spans |
| `LOG_LEVEL` / `LOG_FORMAT` | `INFO` / `json` | `text` for readable local logs |
| `PORT` | `8081` | read by the container's start command (Dockerfile) |

Logs are JSON lines with `severity` and `message`, one record per model call (`model_call`: agent, latency, tokens),
per tool call (`tool_call`), per backend call and per turn (`chat_turn`: latency, tokens, LLM calls, sources).

## Docker

Build context is `codebase/`: `docker build -f agents/Dockerfile -t ag-agents codebase`. The builder stage runs
`uv sync --frozen --no-dev` (so `uv.lock` must be committed), the runtime is `python:3.13-slim-bookworm` as a non-root
user. The root `codebase/.dockerignore` keeps `.venv`, `.env` and caches out of the context.
