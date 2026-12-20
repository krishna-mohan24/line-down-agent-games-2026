"""Standard purchase terms and draft notices (BL-004, t15). Needs Postgres (see conftest.py).

Embeddings are the deterministic fake (bag of words), so semantic scores here are low; the tests pass `min_score`
explicitly. The default 0.55 was tuned on the real model (backend handoff note).
"""

import uuid

import pytest
from ag_common.models import Contract, ContractClause, NoticeDraft
from sqlalchemy import delete, func, select

from app.core.auth import mint_token
from tests.conftest import TEST_PASSWORD
from tests.support import clear_domain as _clear_domain
from tests.support import create_domain, create_terms, load_terms
from tests.support import run as _run
from tests.test_graph import _after_approval, _node


async def _create_all(session) -> None:
    """The test supply chain and purchase terms, without vectors: the first semantic lookup embeds them."""
    await create_domain(session)
    await create_terms(session)


@pytest.fixture()
def seeded(migrated_db):
    _run(_clear_domain)
    _run(_create_all)
    yield
    _run(_clear_domain)
    _run(lambda s: s.execute(delete(ContractClause)))
    _run(lambda s: s.execute(delete(Contract)))


@pytest.fixture()
def on_path(seeded):
    """NorthRiver supplies Brightline and Corvan (g02's after-approval state, test-only)."""
    _run(_after_approval)


def _supplier(ref: str) -> str:
    async def get(session):
        return str((await _node(session, ref)).id)

    return _run(get)


def _notice(client, supplier: str, **over):
    body = {"session_id": "s1", "site": "NorthRiver", "supplier_id": supplier, "clause_nos": ["7.2", "7.3"],
            "body": "Dear supplier, please confirm your stock.", "idempotency_key": f"s1:{supplier}:7.2,7.3", **over}
    return client.post("/api/notices", json=body)


def test_topic_lookup(client, seeded):
    r = client.get("/api/contracts/clauses", params={"topics": "notification"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["match"] == "topics"
    contract = data["contract"]
    assert (contract["title"], contract["version"]) == ("Apex Motors Standard Purchase Terms", "2024-01")
    assert [(c["clause_no"], c["score"]) for c in data["items"]] == [("7.2", None)]
    assert "within 24 hours" in data["items"][0]["body"]

    many = client.get("/api/contracts/clauses", params=[("topics", "cover"), ("topics", "termination")]).json()
    assert [c["clause_no"] for c in many["items"]] == ["8.4", "12.2"]  # numeric order, not text order

    corvan = _supplier("SUP-CORVAN")
    by_supplier = client.get("/api/contracts/clauses", params={"topics": "recovery", "supplier_id": corvan})
    assert [c["clause_no"] for c in by_supplier.json()["items"]] == ["7.3"]

    bad = client.get("/api/contracts/clauses", params={"topics": "lunch"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_topic"
    assert client.get("/api/contracts/clauses").status_code == 422


def test_semantic_lookup_and_below_min_score_is_empty(client, seeded):
    q = "The Supplier shall notify the Buyer in writing of any event that may interrupt supply"
    near = client.get("/api/contracts/clauses", params={"q": q, "min_score": 0.1}).json()
    assert near["match"] == "semantic" and near["items"][0]["clause_no"] == "7.2"
    assert 0.1 <= near["items"][0]["score"] <= 1

    strict = client.get("/api/contracts/clauses", params={"q": q, "min_score": 0.99}).json()
    assert strict == {"contract": near["contract"], "match": "none", "items": []}
    off = client.get("/api/contracts/clauses", params={"q": "volume rebate", "min_score": 0.1}).json()
    assert off["match"] == "none" and off["items"] == []
    # topics that match nothing fall back to q, then to none
    miss = client.get("/api/contracts/clauses", params={"topics": "cover", "q": "volume rebate"})
    assert [c["clause_no"] for c in miss.json()["items"]] == ["8.4"]


def test_notice_is_idempotent_and_listed(client, on_path):
    supplier = _supplier("SUP-BRIGHTLINE")
    first = _notice(client, supplier)
    assert first.status_code == 201, first.text
    n = first.json()
    assert n["status"] == "draft" and n["label"] == "draft: needs approval" and n["approved_at"] is None
    assert n["supplier"] == {"id": supplier, "name": "Brightline Stamping"}
    assert [c["clause_no"] for c in n["clauses"]] == ["7.2", "7.3"]
    again = _notice(client, supplier, body="A different body that must be ignored.")
    assert again.status_code == 200 and again.json() == n
    assert _run(lambda s: s.scalar(select(func.count()).select_from(NoticeDraft))) == 1

    listed = client.get("/api/notices", params={"session_id": "s1"}).json()
    assert listed == {"items": [n]}
    assert client.get("/api/notices", params={"session_id": "other"}).json() == {"items": []}

    unknown = _notice(client, supplier, clause_nos=["99.9"], idempotency_key="k2")
    assert unknown.status_code == 422 and unknown.json()["error"]["code"] == "unknown_clause"


def test_off_path_supplier_is_refused(client, on_path):
    # Halvorsen is not downstream of NorthRiver; an unknown site matches no site node, so there is no path at all.
    refused = _notice(client, _supplier("SUP-HALVORSEN"))
    assert refused.status_code == 422
    assert refused.json()["error"] == {
        "code": "supplier_not_on_confirmed_path",
        "message": refused.json()["error"]["message"],
        "retryable": False,
    }
    assert _notice(client, _supplier("SUP-BRIGHTLINE"), site="Nowhere Foundry", idempotency_key="k3").status_code == 422
    assert _notice(client, str(uuid.uuid4()), idempotency_key="k4").status_code == 422
    assert _run(lambda s: s.scalar(select(func.count()).select_from(NoticeDraft))) == 0


def test_seed_only_state_has_no_confirmed_path(client, seeded):
    # BR1a: NorthRiver is not in the map until a document is approved, so even a tier-1 supplier is refused.
    assert _notice(client, _supplier("SUP-BRIGHTLINE")).status_code == 422


def test_approve_twice_gives_409_and_nothing_is_sent(client, on_path):
    notice = _notice(client, _supplier("SUP-CORVAN")).json()
    ok = client.post(f"/api/notices/{notice['id']}/approve")
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "approved" and ok.json()["label"] == "approved: not sent"
    assert ok.json()["approved_at"] is not None
    second = client.post(f"/api/notices/{notice['id']}/approve")
    assert second.status_code == 409 and second.json()["error"]["code"] == "already_approved"
    missing = client.post(f"/api/notices/{uuid.uuid4()}/approve")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "notice_not_found"
    assert client.post("/api/notices/not-a-uuid/approve").status_code == 404
    # the same key after approval still returns the (approved) notice unchanged
    assert _notice(client, _supplier("SUP-CORVAN")).json()["status"] == "approved"


def test_no_send_route_exists(client):
    paths = [p.lower() for p in client.app.openapi()["paths"]]
    assert any(p.startswith("/api/notices") for p in paths)
    assert not [p for p in paths if "send" in p]


def test_demo_reset_deletes_notices(client, on_path):
    _notice(client, _supplier("SUP-BRIGHTLINE"))
    client.cookies.clear()
    token = mint_token(TEST_PASSWORD, 300)
    assert client.post("/api/admin/demo-reset", headers={"Authorization": f"Bearer {token}"}).status_code == 204
    assert _run(lambda s: s.scalar(select(func.count()).select_from(NoticeDraft))) == 0


def test_first_semantic_lookup_embeds_missing_clauses_once(client, seeded):
    terms = load_terms()

    async def vectors(session):
        return [c.embedding for c in (await session.scalars(select(ContractClause))).all()]

    assert len(_run(vectors)) == len(terms["clauses"]) and all(v is None for v in _run(vectors))
    # a topic lookup never needs a vector
    assert client.get("/api/contracts/clauses", params={"topics": "cover"}).status_code == 200
    assert all(v is None for v in _run(vectors))
    # the first semantic lookup embeds every clause that has none; the second finds them all embedded
    assert client.get("/api/contracts/clauses", params={"q": "late delivery", "min_score": 0.1}).status_code == 200
    assert all(v is not None for v in _run(vectors))


def test_contract_routes_need_auth(anon_client):
    assert anon_client.get("/api/contracts/clauses", params={"topics": "cover"}).status_code == 401
    assert anon_client.post("/api/notices", json={}).status_code == 401
    assert anon_client.get("/api/notices", params={"session_id": "s"}).status_code == 401
    assert anon_client.post(f"/api/notices/{uuid.uuid4()}/approve").status_code == 401
