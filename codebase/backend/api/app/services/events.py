"""Publish domain events. Pub/Sub in the cloud; locally the same push envelope is POSTed to the function container."""

from __future__ import annotations

import asyncio
import logging
from typing import Protocol

import httpx
from ag_common.events import ArticleEvent, to_push_envelope

from app.core.config import Settings

log = logging.getLogger(__name__)


class EventPublisher(Protocol):
    async def publish(self, event: ArticleEvent) -> None: ...

    async def close(self) -> None: ...


class PubSubPublisher:
    def __init__(self, project: str, topic: str) -> None:
        from google.cloud import pubsub_v1

        self._client = pubsub_v1.PublisherClient()
        self._topic = self._client.topic_path(project, topic)

    async def publish(self, event: ArticleEvent) -> None:
        future = self._client.publish(self._topic, event.data_bytes(), **event.attributes())
        message_id = await asyncio.to_thread(future.result, timeout=10)
        log.info("event published", extra={"event_type": event.type, "message_id": message_id})

    async def close(self) -> None:
        await asyncio.to_thread(self._client.stop)


class HttpPublisher:
    """Local development: deliver the event the way a Pub/Sub push subscription would."""

    def __init__(self, url: str) -> None:
        self._url = url
        self._client = httpx.AsyncClient(timeout=30)

    async def publish(self, event: ArticleEvent) -> None:
        resp = await self._client.post(self._url, json=to_push_envelope(event))
        resp.raise_for_status()

    async def close(self) -> None:
        await self._client.aclose()


class NoopPublisher:
    """Tests: remember the events instead of sending them."""

    def __init__(self) -> None:
        self.published: list[ArticleEvent] = []

    async def publish(self, event: ArticleEvent) -> None:
        self.published.append(event)

    async def close(self) -> None:
        return None


def create_publisher(settings: Settings) -> EventPublisher:
    if settings.events_mode == "pubsub":
        return PubSubPublisher(settings.google_cloud_project, settings.events_topic)
    if settings.events_mode == "http":
        return HttpPublisher(settings.events_http_url)
    return NoopPublisher()
