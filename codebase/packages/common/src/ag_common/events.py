"""Events published by the backend and handled by the embed-article function.

Cloud: the backend publishes to Pub/Sub; a push subscription POSTs the push envelope to the function.
Local: the backend POSTs the same envelope straight to the function container, so both paths run the same code.
"""

from __future__ import annotations

import base64
import json
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ValidationError, model_validator

ARTICLE_CREATED = "knowledge.article.created"


class ArticleEvent(BaseModel):
    type: Literal["knowledge.article.created"] = ARTICLE_CREATED
    article_id: uuid.UUID | None = None
    bulk: bool = False  # true = "reindex everything", handled by starting the Cloud Run job

    @model_validator(mode="after")
    def _has_target(self) -> ArticleEvent:
        if self.article_id is None and not self.bulk:
            raise ValueError("an event needs an article_id or bulk=true")
        return self

    def data_bytes(self) -> bytes:
        return self.model_dump_json().encode("utf-8")

    def attributes(self) -> dict[str, str]:
        return {"event_type": self.type}


def to_push_envelope(event: ArticleEvent, message_id: str | None = None) -> dict[str, Any]:
    """Build the JSON body a Pub/Sub push subscription sends (used for local delivery and tests)."""
    return {
        "message": {
            "data": base64.b64encode(event.data_bytes()).decode("ascii"),
            "attributes": event.attributes(),
            "message_id": message_id or uuid.uuid4().hex,
            "publish_time": datetime.now(UTC).isoformat(),
        },
        "subscription": "local",
    }


class InvalidEnvelope(ValueError):
    """The request is not a valid push envelope. Not retryable: acknowledge it so Pub/Sub stops redelivering."""


def parse_push_envelope(body: Any) -> tuple[str, ArticleEvent]:
    """Return (message_id, event) from a Pub/Sub push body."""
    message = body.get("message") if isinstance(body, dict) else None
    if not isinstance(message, dict):
        raise InvalidEnvelope("missing 'message'")
    message_id = str(message.get("message_id") or message.get("messageId") or "")
    try:
        data = json.loads(base64.b64decode(message.get("data", ""), validate=True).decode("utf-8"))
        return message_id, ArticleEvent.model_validate(data)
    except (ValueError, TypeError, ValidationError) as exc:
        raise InvalidEnvelope(f"bad message data: {exc}") from exc
