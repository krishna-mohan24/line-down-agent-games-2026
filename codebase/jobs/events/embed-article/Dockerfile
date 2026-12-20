# embed-article Cloud Run function (functions-framework in a container, deployed as a Cloud Run service). Build context is codebase/ (it needs packages/common):
#   docker build -f jobs/events/embed-article/Dockerfile -t ag-embed-article .        (run from codebase/)
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /src/jobs/events/embed-article
# Dependencies first, from the lockfile: this layer is reused until uv.lock or packages/common changes.
COPY packages/common /src/packages/common
COPY jobs/events/embed-article/pyproject.toml jobs/events/embed-article/uv.lock ./
RUN uv sync --frozen --no-dev
COPY jobs/events/embed-article .

FROM python:3.13-slim-bookworm
RUN useradd --system --uid 10001 app
# A writable HOME for any UID: compose runs the containers as your own user id on Linux (HOST_UID).
ENV HOME=/tmp
# Files stay owned by root (read-only for the app user); only the process runs as `app`.
COPY --from=build /src /src
WORKDIR /src/jobs/events/embed-article
ENV PATH="/src/jobs/events/embed-article/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PORT=8080
USER app
EXPOSE 8080
CMD ["sh", "-c", "exec functions-framework --target=handle --signature-type=http --host=0.0.0.0 --port=${PORT}"]
