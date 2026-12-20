"""Demo reset (BL-001, t02; it re-seeds nothing: client data comes from scripts/load_dataset.py). Needs Postgres."""

import uuid

from ag_common.models import Document, Edge, LinkProposal, Node
from sqlalchemy import delete, select, text

from app.core.auth import mint_token
from tests.conftest import TEST_PASSWORD
from tests.support import TABLES, clear_domain, create_domain, run

EXPECTED = {
    "nodes": 13,
    "edges": 12,
    "production_plans": 2,
    "inventory": 5,
    "shipments": 2,
    "documents": 0,
    "link_proposals": 0,
}


async def _state(session) -> dict:
    counts = {t: await session.scalar(text(f"SELECT count(*) FROM {t}")) for t in TABLES}
    rows = (
        await session.execute(
            text(
                "SELECT s.external_ref, d.external_ref, e.kind, e.material, e.qty, e.source, e.source_ref "
                "FROM edges e JOIN nodes s ON s.id = e.src_id JOIN nodes d ON d.id = e.dst_id ORDER BY 1, 2, 3"
            )
        )
    ).all()
    shipments = (await session.execute(text("SELECT part_id, qty, eta, status FROM shipments ORDER BY qty"))).all()
    return {"counts": counts, "edges": [tuple(r) for r in rows], "shipments": [tuple(r) for r in shipments]}


async def _add_document_link(session) -> None:
    """What BL-003/BL-005 create: a document, a proposal and the approved edge from it."""
    northriver = Node(kind="company", external_ref=f"TEST-NR-{uuid.uuid4().hex[:6]}", name="NorthRiver Aluminum")
    session.add(northriver)
    await session.flush()
    brightline = await session.scalar(select(Node).where(Node.external_ref == "SUP-BRIGHTLINE"))
    doc = Document(gcs_uri="gs://test/doc.pdf", sha256=uuid.uuid4().hex * 2, mime="application/pdf", page_count=1)
    session.add(doc)
    await session.flush()
    proposal = LinkProposal(document_id=doc.id, kind="supplies", src_id=northriver.id, dst_id=brightline.id,
                            status="approved")
    session.add(proposal)
    await session.flush()
    session.add(Edge(src_id=northriver.id, dst_id=brightline.id, kind="supplies", material="aluminum coil",
                     source="document", proposal_id=proposal.id, confirmed_by="test"))


def test_demo_reset_needs_auth(anon_client):
    assert anon_client.post("/api/admin/demo-reset").status_code == 401


def test_demo_reset_drops_derived_data_only_and_does_not_reseed(client):
    run(clear_domain)
    run(create_domain)
    base = run(_state)
    assert base["counts"] == EXPECTED
    run(_add_document_link)
    token = mint_token(TEST_PASSWORD, 300)
    client.cookies.clear()  # use the Bearer token only
    headers = {"Authorization": f"Bearer {token}"}
    r = client.post("/api/admin/demo-reset", headers=headers)
    assert r.status_code == 204, r.text
    first = run(_state)
    assert first["counts"] == {**EXPECTED, "nodes": EXPECTED["nodes"] + 1}  # the test's company node stays
    assert all(source != "document" for *_, source, _ in first["edges"])
    assert first["edges"] == base["edges"] and first["shipments"] == base["shipments"]  # base data untouched
    assert client.post("/api/admin/demo-reset", headers=headers).status_code == 204
    assert run(_state) == first

    # reset does not restore base rows: a deleted inventory row stays deleted (no re-seed)
    run(lambda s: s.execute(delete(Node.__table__.metadata.tables["inventory"])))
    assert client.post("/api/admin/demo-reset", headers=headers).status_code == 204
    assert run(_state)["counts"]["inventory"] == 0
    run(clear_domain)
