"""Start a Cloud Run job execution with plain REST, so it reads like the curl example in the reindex job's README:

    POST https://run.googleapis.com/v2/projects/{project}/locations/{region}/jobs/{job}:run
    Authorization: Bearer <access token of the caller's service account>
    {"overrides": {"containerOverrides": [{"env": [{"name": "ARTICLE_IDS", "value": "id1,id2"}]}]}}

The response is a long-running Operation whose metadata.name is the new execution. The caller's service account
needs roles/run.invoker on the job, or roles/run.jobsExecutorWithOverrides to pass env overrides (see codebase/infra).
"""

from __future__ import annotations

import asyncio
import functools
from typing import Any

import httpx


def job_run_url(project: str, region: str, job: str) -> str:
    return f"https://run.googleapis.com/v2/projects/{project}/locations/{region}/jobs/{job}:run"


def job_run_body(env: dict[str, str] | None = None) -> dict[str, Any]:
    if not env:
        return {}
    overrides = [{"name": name, "value": value} for name, value in env.items()]
    return {"overrides": {"containerOverrides": [{"env": overrides}]}}


@functools.cache
def _credentials():  # cached: google.auth.default() looks credentials up once per process
    import google.auth

    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    return credentials


def _access_token() -> str:
    import google.auth.transport.requests

    credentials = _credentials()
    if not credentials.valid:
        credentials.refresh(google.auth.transport.requests.Request())
    return credentials.token


async def run_job(project: str, region: str, job: str, env: dict[str, str] | None = None) -> str | None:
    """Start one execution of a Cloud Run job and return its name. Raises httpx.HTTPError on failure."""
    token = await asyncio.to_thread(_access_token)
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            job_run_url(project, region, job), json=job_run_body(env), headers={"Authorization": f"Bearer {token}"}
        )
    resp.raise_for_status()
    return resp.json().get("metadata", {}).get("name")
