"""Service settings, read from environment variables.

There are no API keys here on purpose: Gemini is called through Vertex AI with Application Default Credentials
(locally `gcloud auth application-default login`, on Cloud Run the service's own service account).

Settings come only from the process environment, not from a `.env` file: ADK creates its own Gemini clients from
`GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION` in `os.environ`, so both must see the
same values. Locally, load `.env` into the environment with `uv run --env-file .env ...`.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import quote

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # --- Vertex AI / models -------------------------------------------------------------------------------------
    GOOGLE_CLOUD_PROJECT: str = ""
    GOOGLE_CLOUD_LOCATION: str = "global"
    AGENT_MODEL: str = "gemini-3.5-flash"
    LIGHT_MODEL: str = "gemini-3.5-flash-lite"
    # Pro model for hard steps: handwritten pages and the one escalation after failed validation (ADR 004).
    STRONG_MODEL: str = "gemini-3.1-pro-preview"
    # Model for clause matching (contract_obligations). Empty = STRONG_MODEL (ADR 004: decision-critical). Measured
    # 2026-12-18 on the seed's four obligation clauses: Pro 10-18 s (700-1,400 thought tokens, not capped by
    # thinking_budget), Flash 1.9-3.4 s, same four items, all quotes verbatim. Every quote is verified in code anyway.
    CLAUSE_MODEL: str = ""
    # Thinking level sent to every model call ("MINIMAL" keeps thought tokens near zero). Empty = send no
    # thinking_config at all (use this if the pinned model rejects thinking_level).
    THINKING_LEVEL: str = "MINIMAL"

    # --- Backend REST API (agent tools call it) -----------------------------------------------------------------
    BACKEND_BASE_URL: str = "http://localhost:8080"
    BACKEND_TIMEOUT_S: float = 10.0

    # --- Sessions database (ADK DatabaseSessionService) ---------------------------------------------------------
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "agents"
    DB_USER: str = "agents"
    DB_PASSWORD: str = ""
    # Optional full override, e.g. "sqlite+aiosqlite:///./sessions.db" for tests or running without Docker.
    SESSION_DB_URL: str | None = None

    # --- Shared-password access gate (app/core/auth.py) -------------------------------------------------------------
    # Same APP_PASSWORD as the backend (Secret Manager in the cloud). It verifies the browser's session cookie and
    # signs the Bearer token this service sends to the backend. Empty = protected routes answer 503 (fail closed).
    APP_PASSWORD: str = ""

    # --- Guardrails / limits ------------------------------------------------------------------------------------
    MAX_LLM_CALLS: int = Field(default=12, ge=1, le=100)  # per turn (ADK RunConfig)
    REQUEST_TIMEOUT_S: float = Field(default=90.0, gt=0)  # cap on the agent run of one turn
    THOUGHT_TIMEOUT_S: float = Field(default=2.5, gt=0)  # thought-plan call; templates after that
    # Document extraction (doc_extract_links, ADR 004/007): pages in parallel, a per-call timeout with one retry, and
    # a budget for the whole tool inside the turn's REQUEST_TIMEOUT_S. Pages left when it runs out are unreadable.
    DOC_PAGE_CONCURRENCY: int = Field(default=4, ge=1, le=8)
    # Documents read at once when several are attached to one message (BL-011); model calls in flight <= this x pages.
    DOC_CONCURRENCY: int = Field(default=3, ge=1, le=5)
    DOC_MODEL_TIMEOUT_S: float = Field(default=45.0, gt=0)
    DOC_EXTRACT_BUDGET_S: float = Field(default=60.0, gt=0)
    HEARTBEAT_S: float = 15.0  # SSE `: ping` interval

    # --- Ops ----------------------------------------------------------------------------------------------------
    ENABLE_TRACING: bool = False
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: Literal["json", "text"] = "json"  # json for Cloud Logging, text for readable local logs

    @property
    def model_prices(self) -> dict[str, tuple[float, float]]:
        """USD per 1M (input, output) tokens, for the estimated cost logged per model call (BR10).
        ESTIMATES set 2026-12-18 from Vertex AI list prices of the previous Flash-Lite / Flash / Pro generation; check
        the pricing page for the pinned models before quoting a cost."""
        return {
            self.LIGHT_MODEL: (0.10, 0.40),
            self.AGENT_MODEL: (0.30, 2.50),
            self.STRONG_MODEL: (2.00, 12.00),
        }

    @property
    def session_db_url(self) -> str:
        """SQLAlchemy URL for ADK's DatabaseSessionService (password URL-encoded)."""
        if self.SESSION_DB_URL:
            return self.SESSION_DB_URL
        user = quote(self.DB_USER, safe="")
        password = quote(self.DB_PASSWORD, safe="")
        auth = f"{user}:{password}" if password else user
        return f"postgresql+asyncpg://{auth}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
