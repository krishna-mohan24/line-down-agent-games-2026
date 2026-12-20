import uuid

import pytest

from reindex.main import parse_article_ids


def test_no_ids_means_everything():
    assert parse_article_ids(None) is None
    assert parse_article_ids("  ") is None


def test_ids_are_parsed_and_trimmed():
    a, b = uuid.uuid4(), uuid.uuid4()
    assert parse_article_ids(f"{a}, {b},") == [a, b]


def test_bad_id_fails_loudly():
    with pytest.raises(ValueError):
        parse_article_ids("not-a-uuid")
