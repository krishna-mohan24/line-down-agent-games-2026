# Agents service image. Build context is codebase/ (like every Python image here):
#   docker build -f agents/Dockerfile -t ag-agents .        (run from codebase/)
# The context's codebase/.dockerignore keeps .venv, .env and caches out. uv.lock must exist (`uv lock` in agents/).
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /src
# Dependencies first (cached layer), then the app.
COPY agents/pyproject.toml agents/uv.lock agents/
RUN cd agents && uv sync --frozen --no-dev --no-install-project
COPY agents agents
RUN cd agents && uv sync --frozen --no-dev

FROM python:3.13-slim-bookworm
RUN useradd --system --uid 10001 app
# A writable HOME for any UID (compose may run the container as your HOST_UID; libraries cache under HOME).
ENV HOME=/tmp
# Default permissions (world-readable/executable) so compose can run the container as an arbitrary HOST_UID.
COPY --from=build /src/agents /src/agents
WORKDIR /src/agents
ENV PATH="/src/agents/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=8081
USER app
EXPOSE 8081
# Nothing writes into /src/agents at runtime (sessions live in Postgres).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
