"""Text embeddings on Vertex AI (Gemini embedding model), plus a deterministic fake for tests.

Uses the google-genai SDK with Application Default Credentials (`gcloud auth application-default login` locally,
the service's own service account on Cloud Run). No API keys.
"""

from __future__ import annotations

import hashlib
import logging
import math
import time
from typing import Literal, Protocol

from ag_common.models import EMBEDDING_DIM
from ag_common.settings import GcpSettings

log = logging.getLogger(__name__)

TaskType = Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]


class Embedder(Protocol):
    model: str

    async def embed(self, texts: list[str], task_type: TaskType) -> list[list[float]]: ...


class VertexEmbedder:
    """Batched embeddings. Each call has a timeout; the SDK retries 429/5xx and network errors with backoff."""

    def __init__(self, settings: GcpSettings, batch_size: int = 50) -> None:
        from google import genai  # imported lazily so tests with the fake never need credentials
        from google.genai import types

        self.model = settings.embedding_model
        self._batch_size = batch_size
        self._client = genai.Client(
            vertexai=True,
            project=settings.google_cloud_project or None,
            location=settings.embedding_location,
            http_options=types.HttpOptions(
                timeout=30_000,  # milliseconds, per attempt
                retry_options=types.HttpRetryOptions(attempts=3, initial_delay=1, max_delay=8),
            ),
        )

    async def embed(self, texts: list[str], task_type: TaskType) -> list[list[float]]:
        from google.genai import types

        config = types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBEDDING_DIM)
        out: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            started = time.perf_counter()
            resp = await self._client.aio.models.embed_content(model=self.model, contents=batch, config=config)
            latency_ms = round((time.perf_counter() - started) * 1000)
            log.info("embeddings call", extra={"model": self.model, "count": len(batch), "latency_ms": latency_ms})
            out.extend(_normalize(list(e.values or [])) for e in resp.embeddings or [])
        return out


class FakeEmbedder:
    """Deterministic bag-of-words vectors: similar texts share words, so cosine similarity still ranks sensibly."""

    def __init__(self, dim: int = EMBEDDING_DIM, model: str = "fake-embedding") -> None:
        self.dim = dim
        self.model = model

    async def embed(self, texts: list[str], task_type: TaskType) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for word in text.lower().split():
            word = "".join(ch for ch in word if ch.isalnum())
            if not word:
                continue
            h = int.from_bytes(hashlib.sha256(word.encode()).digest()[:8], "big")
            vec[h % self.dim] += 1.0
        return _normalize(vec) if any(vec) else [1.0 / math.sqrt(self.dim)] * self.dim


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def create_embedder(settings: GcpSettings | None = None) -> Embedder:
    settings = settings or GcpSettings()
    if settings.embeddings_fake:
        return FakeEmbedder()
    return VertexEmbedder(settings)
