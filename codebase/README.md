# codebase/

Everything that gets built and deployed lives here. The repository root holds the rules (`AGENTS.md`), the spec
workflow (`specs/`) and the slate (`slates/`).

This folder ships with a **working baseline**: a small but complete agent app that exercises every layer you will
use in the hackathon. Run it, read it, then replace the demo with your own idea (see "Make it yours" below).

```
codebase/
├── frontend/                React chat UI in the style of Gemini Enterprise → Cloud Storage + HTTPS load balancer
├── backend/api/             FastAPI REST API (SQLAlchemy, Alembic, pgvector) → Cloud Run ag-backend
├── agents/                  FastAPI + Google ADK agents, SSE streaming, thought narrator → Cloud Run ag-agents
├── jobs/
│   ├── scheduled/reindex-knowledge/   Cloud Run job (Cloud Scheduler, REST, CI)
│   └── events/embed-article/          Cloud Run function (Pub/Sub push)
├── packages/common/         shared Python: settings, DB models, chunking, embeddings, events
├── infra/                   Terraform for all of the above (read infra/AGENTS.md before changing it)
├── docs/api-contracts.md    the contracts between frontend, agents, backend and functions
├── docker/                  local-only support files (Postgres init)
├── scripts/dev.py           cross-OS local helper: doctor, up, down, logs, test, lock, reindex
├── compose.yaml             the whole stack locally
└── cloudbuild.yaml          generic image build used by CI
```

## The solution: Line Down

Line Down ("See your exposure, your runway and your leverage before the line stops.") replaces the original Help Desk demo (BL-001); its agent's internal id is `blast_radius`. When a supplier's plant goes down, it tells an
automaker's duty manager whether a vehicle is exposed, tracing confirmed supplier links from the plant to parts and
vehicles, with the evidence behind every link. The verdict is decided by a backend rule, never by the model. Vision and
backlog: [`../specs/vision.md`](../specs/vision.md). One question shows the flow:

```
Browser ──POST /agents/chat/stream (SSE)──▶ agents (ADK agent blast_radius, Gemini Flash)
   ▲                                          │ tools: load_skill · graph_trace_exposure
   │  session · thought · step · card ·       ▼
   │  text · sources · suggestion · done   backend  POST /api/graph/exposure ──▶ Postgres (supplier graph,
   │                                                 recursive query; ERP sample data)
```

The knowledge-base pipeline (articles, pgvector search, embed function, reindex job) is still deployed;
the supplier graph and ERP data hold no client data in the repo: load a client data pack through the API with
`python codebase/scripts/load_dataset.py --api <url> --pack <folder>` (ADR 018).

**Things to try:**
- Ask "How is Agentic UX scored?". You'll see:
  - the thinking panel streaming thoughts;
  - tool-step cards (search, then read);
  - the answer streaming with `[1]` citations, and a Sources panel;
  - a **suggested follow-up in the composer placeholder**. Press Tab to use it.
- Ask something unrelated, such as "What's the weather?". The agent says it is not in the knowledge base instead of
  guessing.

**The thought narrator** (`agents/app/streaming/narrator.py`) is a reusable module:
- One small model call at the start of a turn writes a short plan of the steps.
- The narrator releases those lines as the real steps happen.
- No sub-agent spends tokens on "thinking", and no latency is added.
- Tool steps in the same panel are real events.

## Run it locally

You need Docker (Docker Desktop, OrbStack, Podman Desktop or Rancher Desktop), the Google Cloud CLI and Python 3.9+.
Nothing else: Node, uv and Python 3.13 run inside containers.

```bash
gcloud auth application-default login
```

```bash
python3 scripts/dev.py doctor
```

```bash
python3 scripts/dev.py up
```

- On Windows, use `py` instead of `python3`.
- The first `up` creates `codebase/.env`. Set `GOOGLE_CLOUD_PROJECT` in it, then run `up` again.
- Then open http://localhost:5173 and sign in with the local access password, `local-dev-password` (`APP_PASSWORD`
  in `codebase/.env`).

| Service | URL |
|---------|-----|
| UI | http://localhost:5173 |
| Backend API docs | http://localhost:5173/api/docs (after signing in; the docs are behind the gate too) |
| Agents API docs | http://localhost:5173/agents/docs |

**Only Vertex AI is called in the cloud**, with your own login. The containers read your credentials from the gcloud
folder, mounted read-only.

| Task | Command |
|------|---------|
| Run one project's tests | `python3 scripts/dev.py test backend` (also: `agents`, `common`, `reindex`, `embed`) |
| Embed anything missing | `python3 scripts/dev.py reindex` |
| Stop | `python3 scripts/dev.py down` |
| Stop and wipe the local database | `python3 scripts/dev.py down --volumes` |

## Access control (sign-in gate)

The whole app sits behind one shared **access password**, so a leaked URL can't be used to run up the Gemini bill
or read and change your data:

- The UI shows a sign-in screen until the password is accepted. The backend checks it and sets an HttpOnly cookie
  that lasts 7 days.
- **Every** `/api/*` and `/agents/*` route rejects requests without that cookie (`401`). The only exceptions are
  `/api/health`, `/agents/health` and `/api/auth/*`. A middleware in both services (`app/core/auth.py`) denies by
  default, so routes and agents you add are protected without extra code.
- **In the cloud** the password is the Mars CI/CD variable **`APP_PASSWORD`** (masked, hidden, protected, at least 12
  characters). CI stores it in Secret Manager. Share it only with your team and the judges. To rotate it, change the
  variable and use **Run pipeline** on `main`.
- **Sign-in link:** `https://<host>/#access=<password>` (any page works, e.g. `/explore#access=…`) signs in and
  opens the app directly; without it, the sign-in screen shows as usual. URL-encode the password when you build the
  link (`+` → `%2B`, `/` → `%2F`, `=` → `%3D`, `@` → `%40`, `:` → `%3A`). The part after `#` is never sent to the
  server, and the app removes it from the address bar at once. **A link is the password:** share it only where you
  would share the password.
- Server-to-server calls (agents → backend) send `Authorization: Bearer <token>`. See
  [docs/api-contracts.md](docs/api-contracts.md#authentication-shared-access-password).
- **What it doesn't do:** it is not per-person identity, and the static UI files (no data, no secrets) still load for
  anyone. If you need real user accounts, add them on top. Don't remove the gate.

## Deploy

Merging to `main` runs the GitLab pipeline (`.gitlab-ci.yml` at the repo root):

1. Tests run.
2. Terraform validate and plan run. Apply is a **manual** step.
3. Images are built by Cloud Build and deployed to Cloud Run automatically:
   - the migrate job runs first, then the API and the other services;
   - the frontend is uploaded to its bucket.

The first deploy needs the one-time CloudOps setup listed in [`infra/README.md`](infra/README.md) and the team's own
CI/CD variables (`TF_VAR_network`, `TF_VAR_subnetwork` and the access password `APP_PASSWORD`).

## Make it yours

1. **Data.** Replace the seed articles in `backend/api/app/seed/articles/`, or add your own tables:
   - models go in `packages/common`;
   - each schema change needs an Alembic migration;
   - routes go in `backend/api/app/api/routes`.
2. **Agent.** Copy `agents/app/agents/blast_radius/` to a new folder. Change its prompts, tools, stages and card, then
   register it in `agents/app/registry.py`. It appears in the UI's agent picker and gallery automatically.
3. **Background work.** Copy a folder under `jobs/` and add its Terraform, following the recipes in the
   `terraform-gcp` skill.
4. **UI.** Edit the tokens in `frontend/src/styles/tokens.css` and the components under `frontend/src/features/`.
5. **Infra.** Follow [`infra/AGENTS.md`](infra/AGENTS.md). Your coding agent loads it automatically. Run
   `python3 infra/tools/policy_check.py` before pushing.
6. Remove what you don't use, such as the Help Desk seed, the feedback table or the function, together with its
   Terraform.
