"""A person's decisions on proposed links (BL-005). Needs Postgres (see conftest.py).

The proposals here are test fixtures inserted directly (the extraction is the agents' job, BL-003). Every test starts
from the test supply chain (tests/sample_data.py), where NorthRiver is not in the map until a person approves a link.
"""

import uuid

from ag_common.models import Document, Edge, LinkProposal, Node
from sqlalchemy import func, select

from tests.support import run as _run
from tests.test_graph import _node, seeded  # noqa: F401 (fixture)

SITE = "NorthRiver Aluminum"


async def _proposals(session) -> dict[str, str]:
    """Two clear proposals from a site the map lacks, one unclear part, one existing-edge duplicate target."""
    doc = Document(gcs_uri="gs://test/trace.pdf", sha256=uuid.uuid4().hex * 2, mime="application/pdf", page_count=1)
    session.add(doc)
    await session.flush()
    brightline, corvan = await _node(session, "SUP-BRIGHTLINE"), await _node(session, "SUP-CORVAN")
    parts = (await session.scalars(select(Node).where(Node.kind == "part").order_by(Node.name))).all()
    candidates = [{"id": str(p.id), "name": p.name, "kind": "part"} for p in parts[:2]]
    rows = {
        "sheet": LinkProposal(document_id=doc.id, kind="supplies", src_raw=SITE, dst_raw="Brightline Stamping",
                              dst_id=brightline.id, material="aluminum sheet", status="proposed",
                              evidence_quote="NorthRiver supplies aluminum sheet to Brightline"),
        "ingot": LinkProposal(document_id=doc.id, kind="supplies", src_raw=SITE.lower(), dst_raw="Corvan Castings",
                              dst_id=corvan.id, material="aluminum ingot", status="proposed"),
        "unclear": LinkProposal(document_id=doc.id, kind="supplies", src_raw="Halvorsen Glass",
                                dst_raw="Brightline Stamping", dst_id=brightline.id, part_raw="bracket",
                                status="needs_clarification", candidates=candidates),
    }
    session.add_all(rows.values())
    await session.flush()
    return {k: str(v.id) for k, v in rows.items()} | {"part_a": candidates[0]["id"], "part_b": candidates[1]["id"]}


def _decide(client, items, by="Dana Reyes"):
    return client.post("/api/proposals/decisions", json={"decided_by": by, "items": items})


def _approve(pid, **extra):
    return {"proposal_id": pid, "decision": "approve", **extra}


def _results(r) -> list[str]:
    assert r.status_code == 200, r.text
    return [i["result"] for i in r.json()["items"]]


async def _count(session, model, *where) -> int:
    return await session.scalar(select(func.count()).select_from(model).where(*where))


def _exposure(client):
    return client.post("/api/graph/exposure", json={"site": "NorthRiver", "vehicle": "T1 pickup"}).json()


def test_proposed_links_do_not_change_the_exposure_answer(client, seeded):  # noqa: F811 (AC4)
    _run(_proposals)
    before = _exposure(client)
    assert before["verdict"] == "cannot_rule_out" and before["paths"] == []
    assert _run(lambda s: _count(s, Edge, Edge.source == "document")) == 0


def test_approve_adds_evidenced_links_and_the_next_answer_uses_them(client, seeded):  # noqa: F811 (AC2, g02)
    ids = _run(_proposals)
    both = [_approve(ids["sheet"], upstream_complete=True), _approve(ids["ingot"], upstream_complete=True)]
    r = _decide(client, both)
    assert _results(r) == ["approved", "approved"]
    first, second = r.json()["items"]
    assert first["created_nodes"] == [SITE] and second["created_nodes"] == []  # the second reuses the new node
    assert r.json()["counts"] == {"approved": 2}

    async def check(session):
        edges = (await session.scalars(select(Edge).where(Edge.source == "document").order_by(Edge.material))).all()
        sites = (await session.scalars(select(Node).where(Node.kind == "site", Node.name == SITE))).all()
        return edges, sites

    edges, sites = _run(check)
    assert len(sites) == 1 and sites[0].attrs["created_from_proposal"] == ids["sheet"]
    assert sites[0].external_ref.startswith("DOC-")
    assert [e.material for e in edges] == ["aluminum ingot", "aluminum sheet"]
    assert all(e.confirmed_by == "Dana Reyes" and e.confirmed_at and e.proposal_id and e.source_ref is None
               for e in edges)

    data = _exposure(client)
    assert data["verdict"] == "exposed" and data["unknowns"] == [] and len(data["paths"]) == 2
    assert {lk["proposal_id"] for p in data["paths"] for lk in p["links"] if lk["source"] == "document"} == {
        ids["sheet"], ids["ingot"]}


def test_reject_records_who_and_when_and_adds_no_link(client, seeded):  # noqa: F811 (AC3)
    ids = _run(_proposals)
    r = _decide(client, [{"proposal_id": ids["sheet"], "decision": "reject", "upstream_complete": True}])
    assert _results(r) == ["rejected"]

    async def check(session):
        row = await session.get(LinkProposal, uuid.UUID(ids["sheet"]))
        return row.status, row.decided_by, row.decided_at, await _count(session, Edge, Edge.source == "document")

    status, by, at, edges = _run(check)
    assert (status, by, edges) == ("rejected", "Dana Reyes", 0) and at is not None
    assert _exposure(client)["verdict"] == "cannot_rule_out"
    # No node was made for a rejected link, and the flag does nothing on a rejection.
    assert _run(lambda s: _count(s, Node, Node.name == SITE)) == 0


def test_a_decided_proposal_is_not_decided_again(client, seeded):  # noqa: F811
    ids = _run(_proposals)
    assert _results(_decide(client, [_approve(ids["sheet"])])) == ["approved"]
    again = _decide(client, [_approve(ids["sheet"]), {"proposal_id": ids["sheet"], "decision": "reject"}], by="Sam")
    assert _results(again) == ["already_decided", "already_decided"]
    assert again.json()["items"][0]["status"] == "approved"
    assert _run(lambda s: _count(s, Edge, Edge.source == "document")) == 1  # one edge, still the first approver's
    assert _run(lambda s: s.scalar(select(Edge.confirmed_by).where(Edge.source == "document"))) == "Dana Reyes"


def test_the_same_proposal_twice_in_one_batch_writes_one_edge(client, seeded):  # noqa: F811
    ids = _run(_proposals)
    assert _results(_decide(client, [_approve(ids["sheet"]), _approve(ids["sheet"])])) == [
        "approved", "already_decided"]
    assert _run(lambda s: _count(s, Edge, Edge.source == "document")) == 1


def test_unknown_proposal_is_not_found_and_the_rest_still_decide(client, seeded):  # noqa: F811
    ids = _run(_proposals)
    r = _decide(client, [_approve(str(uuid.uuid4())), _approve(ids["sheet"])])
    assert _results(r) == ["not_found", "approved"]


def test_unclear_part_needs_a_candidate_before_it_can_be_approved(client, seeded):  # noqa: F811 (AC1)
    ids = _run(_proposals)
    assert _results(_decide(client, [_approve(ids["unclear"])])) == ["needs_resolution"]
    stranger = {"part_id": str(uuid.uuid4())}
    assert _results(_decide(client, [_approve(ids["unclear"], resolution=stranger)])) == ["invalid_resolution"]

    async def open_and_empty(session):
        row = await session.get(LinkProposal, uuid.UUID(ids["unclear"]))
        return row.status, row.part_id, await _count(session, Edge, Edge.source == "document")

    assert _run(open_and_empty) == ("needs_clarification", None, 0)

    ok = _decide(client, [_approve(ids["unclear"], resolution={"part_id": ids["part_b"]})])
    assert _results(ok) == ["approved"]
    assert _run(lambda s: s.scalar(select(LinkProposal.part_id).where(LinkProposal.id == uuid.UUID(ids["unclear"])))
                ) == uuid.UUID(ids["part_b"])
    # Halvorsen Glass is a company already in the map, so no new node is made.
    assert ok.json()["items"][0]["created_nodes"] == []


def test_a_candidate_must_belong_to_the_proposal_even_when_it_is_clear(client, seeded):  # noqa: F811
    ids = _run(_proposals)
    r = _decide(client, [_approve(ids["sheet"], resolution={"part_id": ids["part_a"]})])
    assert _results(r) == ["invalid_resolution"]


def test_reject_needs_no_resolution(client, seeded):  # noqa: F811
    ids = _run(_proposals)
    assert _results(_decide(client, [{"proposal_id": ids["unclear"], "decision": "reject"}])) == ["rejected"]


def test_a_link_already_in_the_map_is_recorded_without_a_second_edge(client, seeded):  # noqa: F811 (D9)
    ids = _run(_proposals)

    async def existing(session):
        site = Node(kind="site", name=SITE, external_ref="TEST-NR")
        session.add(site)
        await session.flush()
        brightline = await _node(session, "SUP-BRIGHTLINE")
        edge = Edge(src_id=site.id, dst_id=brightline.id, kind="supplies", material="aluminum sheet", source="seed",
                    source_ref="TEST existing")
        session.add(edge)
        await session.flush()
        return str(edge.id)

    edge_id = _run(existing)
    r = _decide(client, [_approve(ids["sheet"])])
    assert _results(r) == ["already_in_map"]
    assert r.json()["items"][0]["edge_id"] == edge_id and r.json()["items"][0]["status"] == "approved"
    assert _run(lambda s: _count(s, Edge, Edge.source == "document")) == 0
    assert _run(lambda s: s.scalar(select(LinkProposal.status).where(LinkProposal.id == uuid.UUID(ids["sheet"])))
                ) == "approved"


def test_upstream_known_changes_only_when_ticked_and_approved(client, seeded):  # noqa: F811 (D2)
    ids = _run(_proposals)

    async def known(session):
        brightline, corvan = await _node(session, "SUP-BRIGHTLINE"), await _node(session, "SUP-CORVAN")
        return brightline.upstream_known, corvan.upstream_known

    start = _run(known)
    _decide(client, [_approve(ids["sheet"])])  # approved, box not ticked
    assert _run(known) == start
    _decide(client, [{"proposal_id": ids["ingot"], "decision": "reject", "upstream_complete": True}])
    assert _run(known) == start
    again = _run(_proposals)
    _decide(client, [_approve(again["ingot"], upstream_complete=True)])
    assert _run(known)[1] is True


def test_names_that_match_two_nodes_need_a_person(client, seeded):  # noqa: F811
    ids = _run(_proposals)

    async def twins(session):
        session.add_all([Node(kind="site", name=SITE, external_ref="TEST-A"),
                         Node(kind="company", name=SITE.upper(), external_ref="TEST-B")])

    _run(twins)
    assert _results(_decide(client, [_approve(ids["sheet"])])) == ["needs_resolution"]
    assert _run(lambda s: _count(s, Edge, Edge.source == "document")) == 0


def test_body_rules_give_422(client, seeded):  # noqa: F811
    ids = _run(_proposals)
    one = _approve(ids["sheet"])
    assert _decide(client, [], by="Dana").status_code == 422
    assert _decide(client, [one] * 51).status_code == 422
    assert _decide(client, [one], by="   ").status_code == 422
    assert _decide(client, [one], by="x" * 81).status_code == 422
    assert _decide(client, [one], by="Dana\x00").status_code == 422
    assert _decide(client, [{"proposal_id": "nope", "decision": "approve"}]).status_code == 422
    assert _decide(client, [{"proposal_id": ids["sheet"], "decision": "send"}]).status_code == 422
    assert _run(lambda s: _count(s, Edge, Edge.source == "document")) == 0
    assert _decide(client, [one] * 50).status_code == 200  # 50 is allowed


def test_the_route_needs_the_access_password(anon_client):
    body = {"decided_by": "Dana", "items": [{"proposal_id": str(uuid.uuid4()), "decision": "approve"}]}
    assert anon_client.post("/api/proposals/decisions", json=body).status_code == 401


def test_demo_reset_removes_nodes_created_from_proposals(client, seeded):  # noqa: F811
    ids = _run(_proposals)
    _decide(client, [_approve(ids["sheet"])])
    assert _run(lambda s: _count(s, Node, Node.name == SITE)) == 1
    assert client.post("/api/admin/demo-reset").status_code == 204
    assert _run(lambda s: _count(s, Node, Node.name == SITE)) == 0
    assert _run(lambda s: _count(s, Node, Node.kind == "company")) > 0  # the client's own nodes stay
