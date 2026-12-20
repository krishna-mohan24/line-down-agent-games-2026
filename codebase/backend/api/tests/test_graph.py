"""Exposure and entity resolution (BL-001, t03). Needs Postgres (see conftest.py).

Every test starts from the test supply chain (tests/sample_data.py, created here, not client data). The
after-approval state (g02) and the extra vehicles and links are test-only fixtures inserted here (BR1a: NorthRiver
enters the map only through an approved document).
"""

import uuid

import pytest
from ag_common.models import Document, Edge, LinkProposal, Node
from sqlalchemy import select, update

from tests.support import clear_domain as _clear_domain
from tests.support import create_domain
from tests.support import run as _run


@pytest.fixture()
def seeded(migrated_db):
    _run(_clear_domain)
    _run(create_domain)
    yield
    _run(_clear_domain)  # the test data does not outlive the test


async def _node(session, ref: str) -> Node:
    return await session.scalar(select(Node).where(Node.external_ref == ref))


async def _after_approval(session) -> None:
    """g02: a tracing document was approved; NorthRiver supplies both tier-1s, whose upstream is now known."""
    site = Node(kind="site", external_ref="TEST-SITE-NR", name="NorthRiver Aluminum")
    session.add(site)
    doc = Document(gcs_uri="gs://test/trace.pdf", sha256=uuid.uuid4().hex * 2, mime="application/pdf", page_count=1)
    session.add(doc)
    await session.flush()
    for ref, material in (("SUP-BRIGHTLINE", "aluminum sheet"), ("SUP-CORVAN", "aluminum ingot")):
        tier1 = await _node(session, ref)
        proposal = LinkProposal(document_id=doc.id, kind="supplies", src_id=site.id, dst_id=tier1.id,
                                status="approved")
        session.add(proposal)
        await session.flush()
        session.add(Edge(src_id=site.id, dst_id=tier1.id, kind="supplies", material=material, source="document",
                         proposal_id=proposal.id, confirmed_by="test"))
    await session.execute(
        update(Node).where(Node.external_ref.in_(["SUP-BRIGHTLINE", "SUP-CORVAN"])).values(upstream_known=True)
    )


async def _cycle(session) -> None:
    """Halvorsen supplies Sandpoint, which already supplies Halvorsen."""
    halvorsen, sandpoint = await _node(session, "SUP-HALVORSEN"), await _node(session, "SUP-SANDPOINT")
    session.add(Edge(src_id=halvorsen.id, dst_id=sandpoint.id, kind="supplies", material="cullet", source="seed",
                     source_ref="TEST cycle"))


async def _second_pickup(session) -> None:
    session.add(Node(kind="vehicle", external_ref="TEST-VEH-T2", name="T2 pickup"))


def _exposure(client, **body):
    return client.post("/api/graph/exposure", json={"site": "NorthRiver", **body})


def test_g01_seeded_t1_cannot_rule_out(client, seeded):
    r = _exposure(client, vehicle="T1 pickup")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["verdict"] == "cannot_rule_out"
    assert data["site"] == {"query": "NorthRiver", "id": None, "name": None, "match": "none",
                            "candidates": []}  # BR1a, BR1d: not in the map
    assert data["vehicle"]["name"] == "T1 pickup"
    assert data["paths"] == []
    assert [(u["name"], u["reason"]) for u in data["unknowns"]] == [
        ("Brightline Stamping", "no upstream records"),
        ("Corvan Castings", "no upstream records"),
    ]
    assert data["checked_vehicles"] == [{**data["vehicle"], "verdict": "cannot_rule_out"}]


def test_g02_after_approval_exposed_with_two_evidenced_paths(client, seeded):
    _run(_after_approval)
    data = _exposure(client, vehicle="T1 pickup").json()
    assert data["verdict"] == "exposed"
    assert data["site"]["name"] == "NorthRiver Aluminum"
    assert data["unknowns"] == []
    assert len(data["paths"]) == 2
    chains = [[n["name"] for n in p["nodes"]] for p in data["paths"]]
    assert chains == [
        ["NorthRiver Aluminum", "Brightline Stamping", "Aluminum hood", "T1 pickup"],
        ["NorthRiver Aluminum", "Corvan Castings", "Aluminum cross-member", "T1 pickup"],
    ]
    for path, material in zip(data["paths"], ("aluminum sheet", "aluminum ingot"), strict=True):
        nodes, links = path["nodes"], path["links"]
        pairs = zip(nodes[:-1], nodes[1:], strict=True)
        assert [(lk["from"], lk["to"]) for lk in links] == [(a["id"], b["id"]) for a, b in pairs]
        doc_link, *erp_links = links
        assert doc_link["kind"] == "supplies" and doc_link["material"] == material
        assert doc_link["source"] == "document" and doc_link["proposal_id"] and doc_link["source_ref"] is None
        assert [lk["kind"] for lk in erp_links] == ["supplies_part", "used_in"]
        assert all(lk["source"] == "erp" and lk["source_ref"] for lk in erp_links)  # ADR 017


def test_all_vehicles_worst_verdict_wins(client, seeded):
    _run(_after_approval)
    data = _exposure(client, vehicle=None).json()
    assert data["vehicle"] is None and data["verdict"] == "exposed"
    assert {c["name"]: c["verdict"] for c in data["checked_vehicles"]} == {
        "C3 crossover": "not_exposed",
        "T1 pickup": "exposed",
    }


def test_g03_c3_not_exposed(client, seeded):
    data = _exposure(client, vehicle="C3 crossover").json()
    assert data["verdict"] == "not_exposed"
    assert data["paths"] == [] and data["unknowns"] == []


def test_br1b_vehicle_without_parts_cannot_rule_out(client, seeded):
    _run(_second_pickup)  # "T2 pickup": a vehicle with no bill of materials
    data = _exposure(client, vehicle="T2 pickup").json()
    assert data["verdict"] == "cannot_rule_out" and data["paths"] == []
    assert [(u["name"], u["reason"], u["tier"], u["part"]) for u in data["unknowns"]] == [
        ("T2 pickup", "no parts recorded for this vehicle", None, None)
    ]
    assert data["unknowns"][0]["id"] == data["vehicle"]["id"] and data["unknowns_total"] == 1
    everything = _exposure(client, vehicle=None).json()
    assert {c["name"]: c["verdict"] for c in everything["checked_vehicles"]}["T2 pickup"] == "cannot_rule_out"
    assert {c["name"]: c["verdict"] for c in everything["checked_vehicles"]}["C3 crossover"] == "not_exposed"


def test_cycle_does_not_loop(client, seeded):
    _run(_cycle)
    r = _exposure(client, vehicle="C3 crossover")
    assert r.status_code == 200, r.text
    assert r.json()["verdict"] == "not_exposed"


def test_depth_cap(client, seeded):
    _run(_after_approval)
    # site -> tier-1 -> part -> vehicle is 3 links: depth 2 stops at the tier-1s (now fully mapped).
    capped = _exposure(client, vehicle="T1 pickup", max_depth=2).json()
    assert capped["verdict"] == "not_exposed" and capped["paths"] == []
    assert _exposure(client, vehicle="T1 pickup", max_depth=3).json()["verdict"] == "exposed"
    assert _exposure(client, vehicle="T1 pickup", max_depth=7).status_code == 422


def test_ambiguous_vehicle_422_with_candidates(client, seeded):
    _run(_second_pickup)
    r = _exposure(client, vehicle="pickup")
    assert r.status_code == 422, r.text
    error = r.json()["error"]
    assert error["code"] == "ambiguous_vehicle"
    assert {c["name"] for c in error["candidates"]} == {"T1 pickup", "T2 pickup"}
    assert _exposure(client, vehicle="t1 pickup").status_code == 200  # an exact name is never ambiguous


def test_unknown_vehicle_404(client, seeded):
    r = _exposure(client, vehicle="Zephyr hovercraft")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "vehicle_not_found"
    assert len(r.json()["error"]["candidates"]) <= 3
    near = _exposure(client, vehicle="C3")  # 0.25 < 0.3: offered, never resolved to (C6)
    assert near.status_code == 404
    assert near.json()["error"]["candidates"][0]["name"] == "C3 crossover"


def test_resolve_returns_ranked_matches(client, seeded):
    r = client.get("/api/entities/resolve", params={"kind": "company", "q": ["Brightline", "glass", "zzzz"]})
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert [i["q"] for i in items] == ["Brightline", "glass", "zzzz"]
    assert items[0]["matches"][0]["name"] == "Brightline Stamping"
    assert items[0]["matches"][0]["score"] >= 0.3
    scores = [m["score"] for i in items for m in i["matches"]]
    assert all(s >= 0.3 for s in scores)
    assert items[2]["matches"] == []
    assert client.get("/api/entities/resolve", params={"kind": "company", "q": ["x"] * 11}).status_code == 422
    assert client.get("/api/entities/resolve", params={"kind": "planet", "q": "x"}).status_code == 422


def test_resolve_parts_by_part_number(client, seeded):
    r = client.get("/api/entities/resolve", params={"kind": "part", "q": ["al-hood-t1", "AL-????-T1", "Aluminum hood"]})
    assert r.status_code == 200, r.text
    exact, smudged, by_name = (i["matches"] for i in r.json()["items"])
    assert exact[0] == {**exact[0], "name": "Aluminum hood", "external_ref": "AL-HOOD-T1", "score": 1.0}
    assert all(exact[0]["score"] - m["score"] >= 0.2 for m in exact[1:])  # a clear best match
    # A smudged part number offers both T1 aluminum parts, with no clear winner (the agent must ask, C6/BR4).
    top_two = {m["external_ref"] for m in smudged[:2]}
    assert top_two == {"AL-HOOD-T1", "AL-XMBR-T1"}
    assert smudged[0]["score"] == smudged[1]["score"] < 0.6  # below the agent's clear-match score, no lead
    assert by_name[0]["external_ref"] == "AL-HOOD-T1"


def test_routes_need_auth(anon_client):
    assert anon_client.post("/api/graph/exposure", json={"site": "NorthRiver"}).status_code == 401
    assert anon_client.get("/api/entities/resolve", params={"kind": "site", "q": "x"}).status_code == 401
