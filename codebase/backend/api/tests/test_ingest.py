"""Domain data in through the API (ADR 018). Needs Postgres (see conftest.py). Data here is made up by the tests."""

from sqlalchemy import text

from tests.sample_data import ERP, GRAPH
from tests.support import clear_domain as _clear_domain
from tests.support import load_terms
from tests.support import run as _run

TINY_GRAPH = {
    "nodes": [
        {"kind": "vehicle", "external_ref": "V-1", "name": "Vehicle one"},
        {"kind": "part", "external_ref": "P-1", "name": "Part one"},
        {"kind": "company", "external_ref": "C-1", "name": "Company one", "upstream_known": False},
    ],
    "edges": [
        {"src": "C-1", "dst": "P-1", "kind": "supplies_part", "source": "erp", "source_ref": "ERP rec 1"},
        {"src": "P-1", "dst": "V-1", "kind": "used_in", "source": "erp", "source_ref": "ERP rec 2", "qty": 2},
    ],
}


async def _count(session, table: str) -> int:
    return await session.scalar(text(f"SELECT count(*) FROM {table}"))


def test_ingest_needs_auth(anon_client):
    assert anon_client.post("/api/ingest/graph", json=TINY_GRAPH).status_code == 401
    assert anon_client.post("/api/ingest/erp", json={}).status_code == 401
    assert anon_client.post("/api/ingest/terms", json={}).status_code == 401


def test_graph_ingest_is_idempotent_and_never_deletes(migrated_db, client):
    _run(_clear_domain)
    first = client.post("/api/ingest/graph", json=TINY_GRAPH)
    assert first.status_code == 200, first.text
    assert first.json() == {"counts": {"nodes": 3, "edges": 2}}
    client.post("/api/ingest/graph", json=TINY_GRAPH)
    assert (_run(lambda s: _count(s, "nodes")), _run(lambda s: _count(s, "edges"))) == (3, 2)
    client.post("/api/ingest/graph", json={"nodes": [TINY_GRAPH["nodes"][0]], "edges": []})  # a smaller payload
    assert (_run(lambda s: _count(s, "nodes")), _run(lambda s: _count(s, "edges"))) == (3, 2)


def test_graph_ingest_rejects_document_source_and_unknown_refs(migrated_db, client):
    _run(_clear_domain)
    doc_edge = {**TINY_GRAPH["edges"][0], "source": "document"}
    assert client.post("/api/ingest/graph", json={**TINY_GRAPH, "edges": [doc_edge]}).status_code == 422
    no_ref = {**TINY_GRAPH["edges"][0], "source_ref": ""}
    assert client.post("/api/ingest/graph", json={**TINY_GRAPH, "edges": [no_ref]}).status_code == 422
    unknown = {"nodes": [], "edges": [{**TINY_GRAPH["edges"][0], "src": "NOPE"}]}
    r = client.post("/api/ingest/graph", json=unknown)
    assert r.status_code == 422 and "NOPE" in r.text
    assert _run(lambda s: _count(s, "edges")) == 0


async def _approve_document_link(session) -> None:
    """A person approved a document link C-1 -> P-1 (BR3): a document, a proposal and the edge from it."""
    import uuid

    from ag_common.models import Document, Edge, LinkProposal, Node
    from sqlalchemy import select

    src = await session.scalar(select(Node).where(Node.external_ref == "C-1"))
    dst = await session.scalar(select(Node).where(Node.external_ref == "P-1"))
    doc = Document(gcs_uri="gs://test/d.pdf", sha256=uuid.uuid4().hex * 2, mime="application/pdf", page_count=1)
    session.add(doc)
    await session.flush()
    proposal = LinkProposal(document_id=doc.id, kind="supplies_part", src_id=src.id, dst_id=dst.id, status="approved")
    session.add(proposal)
    await session.flush()
    session.add(
        Edge(
            src_id=src.id,
            dst_id=dst.id,
            kind="supplies_part",
            source="document",
            proposal_id=proposal.id,
            confirmed_by="test",
        )
    )


def test_graph_ingest_keeps_a_document_link(migrated_db, client):
    _run(_clear_domain)
    client.post("/api/ingest/graph", json={"nodes": TINY_GRAPH["nodes"], "edges": []})
    _run(_approve_document_link)
    r = client.post("/api/ingest/graph", json={"nodes": [], "edges": [TINY_GRAPH["edges"][0]]})
    assert r.status_code == 200, r.text
    assert _run(lambda s: s.scalar(text("SELECT source FROM edges WHERE kind = 'supplies_part'"))) == "document"


def test_erp_ingest_loads_plans_inventory_and_shipments(migrated_db, client):
    _run(_clear_domain)
    assert client.post("/api/ingest/graph", json=GRAPH).status_code == 200
    erp = {
        **ERP,
        "shipments": [
            {"part": s["part"], "qty": s["qty"], "status": s["status"], "eta": "2030-01-07"} for s in ERP["shipments"]
        ],
    }
    r = client.post("/api/ingest/erp", json=erp)
    assert r.status_code == 200, r.text
    assert r.json()["counts"] == {"production_plans": 2, "inventory": 5, "shipments": 2}
    client.post("/api/ingest/erp", json=erp)  # idempotent
    assert _run(lambda s: _count(s, "shipments")) == 2 and _run(lambda s: _count(s, "inventory")) == 5
    bad = client.post("/api/ingest/erp", json={"inventory": [{"part": "NOPE", "location": "L", "on_hand_qty": 1}]})
    assert bad.status_code == 422


async def _clear_terms(session) -> None:
    await session.execute(text("TRUNCATE contract_clauses, contracts, nodes, edges CASCADE"))


def _terms(refs: list[str]) -> dict:
    data = load_terms()
    data["supplier_refs"] = refs
    return data


def test_terms_ingest_loads_links_and_is_idempotent(migrated_db, client):
    _run(_clear_terms)
    assert client.post("/api/ingest/graph", json=TINY_GRAPH).status_code == 200
    body = _terms(["C-1"])
    first = client.post("/api/ingest/terms", json=body)
    assert first.status_code == 200, first.text
    n = len(body["clauses"])
    assert first.json()["counts"] == {"contracts": 1, "clauses": n, "clauses_changed": n, "suppliers": 1}

    again = client.post("/api/ingest/terms", json=body).json()["counts"]
    assert again["clauses_changed"] == 0  # nothing changed, nothing rewritten

    async def state(session):
        return (
            await _count(session, "contracts"),
            await _count(session, "contract_clauses"),
            await session.scalar(text("SELECT count(*) FROM nodes WHERE terms_contract_id IS NOT NULL")),
        )

    assert _run(state) == (1, n, 1)


def test_terms_ingest_resets_the_embedding_only_when_the_wording_changes(migrated_db, client):
    _run(_clear_terms)
    client.post("/api/ingest/graph", json=TINY_GRAPH)
    body = _terms(["C-1"])
    client.post("/api/ingest/terms", json=body)

    async def embed_all(session):
        await session.execute(text("UPDATE contract_clauses SET embedding = array_fill(0.1::real, ARRAY[768])::vector"))

    async def embedded(session):
        return await session.scalar(text("SELECT count(*) FROM contract_clauses WHERE embedding IS NOT NULL"))

    _run(embed_all)
    client.post("/api/ingest/terms", json=body)
    assert _run(embedded) == len(body["clauses"])  # same terms: vectors kept

    reworded = _terms(["C-1"])
    reworded["clauses"][0]["body"] += " Reworded."
    assert client.post("/api/ingest/terms", json=reworded).json()["counts"]["clauses_changed"] == 1
    assert _run(embedded) == len(body["clauses"]) - 1  # only the reworded clause lost its vector


def test_terms_ingest_rejects_unknown_suppliers_and_topics_and_writes_nothing(migrated_db, client):
    _run(_clear_terms)
    client.post("/api/ingest/graph", json=TINY_GRAPH)
    unknown = client.post("/api/ingest/terms", json=_terms(["C-1", "NOPE"]))
    assert unknown.status_code == 422 and "NOPE" in unknown.text
    not_a_company = client.post("/api/ingest/terms", json=_terms(["P-1"]))  # a part is not a supplier
    assert not_a_company.status_code == 422
    bad_topic = _terms(["C-1"])
    bad_topic["clauses"][0]["topics"] = ["made_up_topic"]
    assert client.post("/api/ingest/terms", json=bad_topic).status_code == 422

    async def counts(session):
        return await _count(session, "contracts"), await _count(session, "contract_clauses")

    assert _run(counts) == (0, 0)
