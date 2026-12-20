import uuid

import pytest
from ag_common.events import ArticleEvent, to_push_envelope

import main


def test_malformed_message_is_acked_not_retried():
    assert main.process({"nope": 1})[1] == 204
    assert main.process(None)[1] == 204
    assert main.process({"message": "not-a-dict"})[1] == 204


def test_article_event_embeds_that_article(monkeypatch):
    seen = []

    async def fake_embed(event):
        seen.append(event.article_id)
        return 3

    monkeypatch.setattr(main, "embed_article", fake_embed)
    article_id = uuid.uuid4()
    text, status = main.process(to_push_envelope(ArticleEvent(article_id=article_id)))
    assert (text, status) == ("embedded 3 chunks", 200)
    assert seen == [article_id]


def test_bulk_event_starts_the_job(monkeypatch):
    async def fake_start():
        return "executions/x"

    monkeypatch.setattr(main, "start_reindex_job", fake_start)
    assert main.process(to_push_envelope(ArticleEvent(bulk=True))) == ("reindex started", 200)


@pytest.mark.parametrize("error", [RuntimeError("db down"), TimeoutError()])
def test_transient_failure_returns_500_so_pubsub_retries(monkeypatch, error):
    async def boom(event):
        raise error

    monkeypatch.setattr(main, "embed_article", boom)
    assert main.process(to_push_envelope(ArticleEvent(article_id=uuid.uuid4())))[1] == 500
