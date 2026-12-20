# Reindex Cloud Run job. Build context is codebase/ (it needs packages/common):
#   docker build -f jobs/scheduled/reindex-knowledge/Dockerfile -t ag-reindex-knowledge .        (run from codebase/)
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /src/jobs/scheduled/reindex-knowledge
# Dependencies first, from the lockfile: this layer is reused until uv.lock or packages/common changes.
COPY packages/common /src/packages/common
COPY jobs/scheduled/reindex-knowledge/pyproject.toml jobs/scheduled/reindex-knowledge/uv.lock ./
RUN uv sync --frozen --no-dev
COPY jobs/scheduled/reindex-knowledge .

FROM python:3.13-slim-bookworm
RUN useradd --system --uid 10001 app
# A writable HOME for any UID: compose runs the containers as your own user id on Linux (HOST_UID).
ENV HOME=/tmp
# Files stay owned by root (read-only for the app user); only the process runs as `app`.
COPY --from=build /src /src
WORKDIR /src/jobs/scheduled/reindex-knowledge
ENV PATH="/src/jobs/scheduled/reindex-knowledge/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER app
CMD ["python", "-m", "reindex.main"]
