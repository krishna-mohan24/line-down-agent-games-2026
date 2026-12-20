"""API tests against a real Postgres + pgvector. Skipped when no database is reachable (see conftest.py)."""

import asyncio

from ag_common.db import create_engine, create_session_factory
from ag_common.embeddings import FakeEmbedder
from ag_common.indexing import embed_pending_chunks
from ag_common.settings import DbSettings


def _embed_all() -> int:
    async def run() -> int:
        engine = create_engine(DbSettings())
        try:
            async with create_session_factory(engine)() as session:
                return await embed_pending_chunks(session, FakeEmbedder(dim=768))
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok", "vector": "ok"}


def test_create_search_and_get_article(client):
    r = client.post(
        "/api/knowledge/articles",
        json={"title": "Coffee machine policy", "body": "# Coffee\n\nThe espresso machine is cleaned every Friday."},
    )
    assert r.status_code == 201, r.text
    article = r.json()
    assert article["slug"] == "coffee-machine-policy"
    assert article["chunk_count"] == 1 and article["embedded_count"] == 0

    assert _embed_all() >= 1
    assert _embed_all() == 0  # idempotent: nothing left to embed

    r = client.post("/api/knowledge/search", json={"query": "when is the espresso machine cleaned", "min_score": 0.1})
    assert r.status_code == 200
    results = r.json()["results"]
    assert results and results[0]["slug"] == "coffee-machine-policy"

    r = client.get(f"/api/knowledge/articles/{article['id']}")
    assert r.json()["embedded_count"] == 1
    assert client.get("/api/knowledge/articles/coffee-machine-policy").status_code == 200


def test_search_returns_empty_list_when_nothing_matches(client):
    r = client.post("/api/knowledge/search", json={"query": "zebra quantum lasagna", "min_score": 0.99})
    assert r.status_code == 200
    assert r.json()["results"] == []


def test_duplicate_slug_conflicts(client):
    body = {"slug": "dup-check", "title": "Dup", "body": "text"}
    assert client.post("/api/knowledge/articles", json=body).status_code == 201
    r = client.post("/api/knowledge/articles", json=body)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"


def test_unknown_article_has_error_shape(client):
    r = client.get("/api/knowledge/articles/does-not-exist")
    assert r.status_code == 404
    error = {"code": "not_found", "message": "Article 'does-not-exist' not found", "retryable": False}
    assert r.json() == {"error": error}


def test_validation_error_shape(client):
    r = client.post("/api/knowledge/search", json={"query": "", "top_k": 50})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


def test_feedback(client):
    r = client.post(
        "/api/feedback", json={"session_id": "s1", "message_id": "m1", "user_id": "u1", "rating": 1, "comment": "great"}
    )
    assert r.status_code == 201 and "id" in r.json()
    bad = {"session_id": "s", "message_id": "m", "user_id": "u", "rating": 5}
    assert client.post("/api/feedback", json=bad).status_code == 422


def test_reindex_local_mode_explains_how_to_run(client):
    r = client.post("/api/jobs/reindex", json={})
    assert r.status_code == 202
    assert r.json()["mode"] == "local"
    assert "docker compose run --rm reindex" in r.json()["message"]


def test_article_is_saved_even_if_the_event_cannot_be_published(client):
    class FailingPublisher:
        async def publish(self, event):
            raise RuntimeError("pubsub down")

        async def close(self):
            return None

    client.app.state.publisher = FailingPublisher()
    r = client.post("/api/knowledge/articles", json={"title": "Publish failure", "body": "Saved anyway."})
    assert r.status_code == 201, r.text
    assert client.get("/api/knowledge/articles/publish-failure").status_code == 200
