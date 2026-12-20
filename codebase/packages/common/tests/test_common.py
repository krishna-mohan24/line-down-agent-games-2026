import base64
import json
import math
import uuid

import pytest

from ag_common.chunking import chunk_markdown, content_hash
from ag_common.embeddings import FakeEmbedder
from ag_common.events import ArticleEvent, InvalidEnvelope, parse_push_envelope, to_push_envelope
from ag_common.jobs import job_run_body, job_run_url
from ag_common.settings import DbSettings


def test_chunks_keep_title_and_heading_path():
    md = "# Judging\n\nIntro.\n\n## Agentic UX\n\nEasy to use. Easy to trust."
    chunks = chunk_markdown(md, title="How judging works")
    assert len(chunks) == 2
    assert chunks[1].startswith("How judging works > Judging > Agentic UX")
    assert "Easy to trust" in chunks[1]


def test_long_paragraph_is_split_under_limit():
    chunks = chunk_markdown("x" * 5000, max_chars=1000)
    assert len(chunks) == 5
    assert all(len(c) <= 1000 for c in chunks)


def test_content_hash_is_stable():
    assert content_hash("a") == content_hash("a") != content_hash("b")


async def test_fake_embedder_ranks_similar_text_higher():
    e = FakeEmbedder(dim=256)
    texts = ["agentic ux scoring", "how agentic ux is scored", "terraform state bucket"]
    q, near, far = await e.embed(texts, "RETRIEVAL_QUERY")
    cos = lambda a, b: sum(x * y for x, y in zip(a, b, strict=True))  # noqa: E731 (vectors are normalized)
    assert cos(q, near) > cos(q, far)
    assert math.isclose(sum(v * v for v in q), 1.0, rel_tol=1e-6)


def test_push_envelope_round_trip():
    event = ArticleEvent(article_id=uuid.uuid4())
    message_id, parsed = parse_push_envelope(to_push_envelope(event, message_id="m1"))
    assert message_id == "m1"
    assert parsed == event


@pytest.mark.parametrize(
    "body",
    [
        None,
        {},
        ["not", "a", "dict"],
        {"message": "not-a-dict"},
        {"message": {"data": "not-base64!"}},
        {"message": {"data": base64.b64encode(json.dumps({"type": "x"}).encode()).decode()}},
        # valid type but nothing to do: no article_id and not bulk
        {"message": {"data": base64.b64encode(json.dumps({"type": "knowledge.article.created"}).encode()).decode()}},
    ],
)
def test_bad_envelopes_are_rejected(body):
    with pytest.raises(InvalidEnvelope):
        parse_push_envelope(body)


def test_db_url_escapes_password():
    s = DbSettings(db_password="p@ss:/word", db_host="h", database_url=None)
    assert s.async_url == "postgresql+asyncpg://app:p%40ss%3A%2Fword@h:5432/app"


def test_job_run_url_and_body():
    url = job_run_url("proj", "us-central1", "ag-reindex-knowledge")
    assert url == "https://run.googleapis.com/v2/projects/proj/locations/us-central1/jobs/ag-reindex-knowledge:run"
    assert job_run_body(None) == {}
    body = job_run_body({"ARTICLE_IDS": "a,b"})
    assert body == {"overrides": {"containerOverrides": [{"env": [{"name": "ARTICLE_IDS", "value": "a,b"}]}]}}
