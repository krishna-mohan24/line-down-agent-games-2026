# Backend API image. Build context is codebase/ (it needs packages/common):
#   docker build -f backend/api/Dockerfile -t ag-backend .        (run from codebase/)
# The same image runs the ag-db-migrate Cloud Run job with: python -m app.migrate
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /src/backend/api
# Dependencies first, from the lockfile: this layer is reused until uv.lock or packages/common changes.
COPY packages/common /src/packages/common
COPY backend/api/pyproject.toml backend/api/uv.lock ./
RUN uv sync --frozen --no-dev
COPY backend/api .

FROM python:3.13-slim-bookworm
RUN useradd --system --uid 10001 app
# A writable HOME for any UID: compose runs the containers as your own user id on Linux (HOST_UID).
ENV HOME=/tmp
# Files stay owned by root (read-only for the app user); only the process runs as `app`.
COPY --from=build /src /src
WORKDIR /src/backend/api
ENV PATH="/src/backend/api/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PORT=8080
USER app
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
