"""Suppliers with no upstream records: ranked shortlist, total, paging, CSV (BL-009, t30). Needs Postgres.

Every name here is invented by the test (neutral, not client data) and created in the test database.
"""

import time
import uuid
from datetime import UTC, datetime

import pytest
from ag_common.models import Edge, Inventory, Node, ProductionPlan

from tests.support import clear_domain as _clear_domain
from tests.support import run as _run

SITE = "Site Q"


def _edge(src, dst, kind, qty=None):
    return Edge(src_id=src.id, dst_id=dst.id, kind=kind, qty=qty, source="seed", source_ref="TEST unknowns")


async def _chain(session) -> None:
    """Vehicle V, line A at 100/day. Part A: 2.0 days, one supplier. Part B: 10 days, two suppliers (one has a
    tier-2 supplier). Part C: no ERP rows, four suppliers."""
    veh = Node(kind="vehicle", name="Vehicle V", external_ref="V")
    session.add(veh)
    parts = {k: Node(kind="part", name=f"Part {k}", external_ref=f"P-{k}") for k in "ABC"}
    session.add_all(parts.values())
    comp = {n: Node(kind="company", name=n) for n in ("S01", "S02", "S03", "S04", "S05", "S06", "S07", "T21")}
    session.add_all(comp.values())
    await session.flush()
    session.add(ProductionPlan(vehicle_id=veh.id, line="Line A", daily_build_rate=100, weekly_revenue_usd=1000))
    now = datetime.now(UTC)
    session.add(Inventory(part_id=parts["A"].id, location="Line A", on_hand_qty=200, as_of=now))
    session.add(Inventory(part_id=parts["B"].id, location="Line A", on_hand_qty=1000, as_of=now))
    for p in parts.values():
        session.add(_edge(p, veh, "used_in", 1))
    for part, names in (("A", ["S01"]), ("B", ["S02", "S03"]), ("C", ["S04", "S05", "S06", "S07"])):
        for n in names:
            session.add(_edge(comp[n], parts[part], "supplies_part"))
    session.add(_edge(comp["T21"], comp["S02"], "supplies"))


@pytest.fixture()
def chain(migrated_db):
    _run(_clear_domain)
    _run(_chain)
    yield
    _run(_clear_domain)


def _exposure(client, **body):
    return client.post("/api/graph/exposure", json={"site": SITE, "vehicle": "Vehicle V", **body})


def test_shortlist_total_and_order(client, chain):
    data = _exposure(client).json()
    assert data["verdict"] == "cannot_rule_out"
    assert data["unknowns_total"] == 8
    # lowest runway first; tier 1 before tier 2; single-source part first; then name; no runway data last
    assert [u["name"] for u in data["unknowns"]] == ["S01", "S02", "S03", "T21", "S04"]
    first = data["unknowns"][0]
    assert (first["tier"], first["part"], first["tier1"], first["runway_days"], first["single_source"]) == (
        1, "Part A", "S01", 2.0, True)
    t2 = data["unknowns"][3]
    assert (t2["tier"], t2["tier1"], t2["runway_days"]) == (2, "S02", 10.0)
    last = data["unknowns"][4]
    assert last["runway_days"] is None and last["part"] == "Part C"  # "no runway data"


def test_page_continues_the_same_order(client, chain):
    page1 = client.get("/api/graph/unknowns", params={"site": SITE, "vehicle": "Vehicle V", "limit": 5}).json()
    assert page1["total"] == 8 and page1["next_offset"] == 5
    page2 = client.get(
        "/api/graph/unknowns", params={"site": SITE, "vehicle": "Vehicle V", "limit": 5, "offset": 5}
    ).json()
    assert [u["name"] for u in page2["items"]] == ["S05", "S06", "S07"] and page2["next_offset"] is None
    shortlist = [u["name"] for u in _exposure(client).json()["unknowns"]]
    assert shortlist == [u["name"] for u in page1["items"]]


def test_paging_limits_are_validated(client, chain):
    bad = client.get("/api/graph/unknowns", params={"site": SITE, "limit": 101})
    assert bad.status_code == 422
    assert client.get("/api/graph/unknowns", params={"site": SITE, "offset": -1}).status_code == 422


def test_verdict_does_not_depend_on_limit_or_page(client, chain):
    verdict = _exposure(client).json()["verdict"]
    for params in ({"limit": 1}, {"limit": 100, "offset": 7}, {"offset": 50}):
        r = client.get("/api/graph/unknowns", params={"site": SITE, "vehicle": "Vehicle V", **params})
        assert r.status_code == 200
    assert _exposure(client).json()["verdict"] == verdict == "cannot_rule_out"


def test_csv_has_every_supplier_and_defuses_formulas(client, chain):
    async def rename(session):
        from sqlalchemy import update

        await session.execute(update(Node).where(Node.name == "S07").values(name="=SUM(1+1)"))

    _run(rename)
    r = client.get("/api/graph/unknowns/export", params={"site": SITE, "vehicle": "Vehicle V"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    lines = r.text.strip().split("\n")
    assert lines[0].startswith("name,tier,tier_1_supplier,part,runway_days,single_source,reason")
    assert len(lines) == 1 + 8  # header and every supplier, not only the shortlist
    assert "'=SUM(1+1)" in r.text and "\n=SUM" not in r.text
    assert "no runway data" in r.text


def test_five_or_fewer_are_all_shown(client, chain):
    async def trim(session):
        from sqlalchemy import update

        await session.execute(update(Node).where(Node.name.in_(["S04", "S05", "S06", "S07", "T21"]))
                              .values(upstream_known=True))

    _run(trim)
    data = _exposure(client).json()
    assert data["unknowns_total"] == 3 == len(data["unknowns"])


def test_a_supplier_on_two_parts_is_listed_once_by_its_most_urgent(client, chain):
    async def second_part(session):
        from sqlalchemy import select

        s04 = await session.scalar(select(Node).where(Node.name == "S04"))
        part_a = await session.scalar(select(Node).where(Node.name == "Part A"))
        session.add(_edge(s04, part_a, "supplies_part"))

    _run(second_part)
    data = client.get("/api/graph/unknowns", params={"site": SITE, "vehicle": "Vehicle V", "limit": 100}).json()
    names = [u["name"] for u in data["items"]]
    assert names.count("S04") == 1 and data["total"] == 8
    s04 = next(u for u in data["items"] if u["name"] == "S04")
    assert s04["part"] == "Part A" and s04["runway_days"] == 2.0 and s04["single_source"] is False


def test_routes_need_auth(anon_client):
    assert anon_client.get("/api/graph/unknowns", params={"site": SITE}).status_code == 401
    assert anon_client.get("/api/graph/unknowns/export", params={"site": SITE}).status_code == 401


def test_two_thousand_suppliers_answer_quickly_with_five_names(client, migrated_db):
    """AC6, backend part: a synthetic tree of 2,000 suppliers. The shortlist is 5 whatever the size."""

    async def big(session):
        veh = Node(kind="vehicle", name="Vehicle V", external_ref="V")
        part = Node(kind="part", name="Part A", external_ref="P-A")
        session.add_all([veh, part])
        await session.flush()
        session.add(_edge(part, veh, "used_in", 1))
        companies = [Node(kind="company", name=f"Supplier {i:04d}", id=uuid.uuid4()) for i in range(2000)]
        session.add_all(companies)
        await session.flush()
        session.add_all([_edge(c, part, "supplies_part") for c in companies])

    _run(_clear_domain)
    try:
        _run(big)
        start = time.monotonic()
        data = _exposure(client).json()
        elapsed = time.monotonic() - start
        assert data["unknowns_total"] == 2000 and len(data["unknowns"]) == 5
        assert elapsed < 3.0, f"answer took {elapsed:.1f} s"
    finally:
        _run(_clear_domain)
