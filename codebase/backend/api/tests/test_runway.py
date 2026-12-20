"""Runway and revenue at risk (BL-002, t07). Needs Postgres (see conftest.py).

Starts from the test supply chain; the after-approval state is BL-001's test-only NorthRiver fixture (never seeded).
"""

from ag_common.models import Inventory, Node, ProductionPlan, Shipment
from sqlalchemy import delete, select, update

from tests.support import add_production_days
from tests.support import run as _run
from tests.test_graph import _after_approval, seeded  # noqa: F401 (fixture)


def _runway(client, **params):
    return client.get("/api/erp/runway", params={"vehicle": "T1 pickup", "site": "NorthRiver", **params})


def _parts(data) -> dict:
    return {p["part"]: p for p in data["parts"]}


async def _part_id(session, ref: str):
    return await session.scalar(select(Node.id).where(Node.external_ref == ref))


def test_g09_g10_runway_and_revenue_once(client, seeded):  # noqa: F811
    _run(_after_approval)
    r = _runway(client)
    assert r.status_code == 200, r.text
    data = r.json()
    hood, xmbr = _parts(data)["Aluminum hood"], _parts(data)["Aluminum cross-member"]
    assert hood == {"part": "Aluminum hood", "part_ref": "AL-HOOD-T1", "on_hand": 4200, "daily_usage": 840,
                    "in_transit_counted": [{"qty": 840, "eta_day": 2}],
                    "in_transit_excluded": [{"qty": 1680, "eta_day": 9}],  # due after the day-6 stock-out
                    "days": 6.0, "missing": []}
    assert xmbr["days"] == 7.0 and xmbr["on_hand"] == 5880 and xmbr["missing"] == []
    assert data["line"] == {"name": "Dearborn", "days": 6.0, "limiting_part": "Aluminum hood"}
    assert len(data["parts"]) == 2  # two paths, one per part
    assert data["revenue_weekly_usd"] == 210_000_000 and data["revenue_counted_once"] is True  # not 420M
    assert data["unit"] == "production_days" and data["excludes"] == "supplier-held stock"
    assert data["vehicle"] == "T1 pickup" and data["site"] == "NorthRiver" and data["note"] is None


def test_missing_inventory_gives_no_estimate(client, seeded):  # noqa: F811
    async def drop_xmbr_stock(session):
        await session.execute(delete(Inventory).where(Inventory.part_id == await _part_id(session, "AL-XMBR-T1")))

    _run(_after_approval)
    _run(drop_xmbr_stock)
    data = _runway(client).json()
    xmbr = _parts(data)["Aluminum cross-member"]
    assert xmbr["days"] is None and xmbr["missing"] == ["on_hand"] and xmbr["on_hand"] is None
    assert data["line"] == {"name": "Dearborn", "days": 6.0, "limiting_part": "Aluminum hood"}
    assert data["note"] == "runway not computed for Aluminum cross-member (missing data); the line value leaves it out"


def test_build_rate_zero_is_missing(client, seeded):  # noqa: F811
    async def stop_line(session):
        await session.execute(update(ProductionPlan).values(daily_build_rate=0))

    _run(_after_approval)
    _run(stop_line)
    data = _runway(client).json()
    assert all(p["days"] is None and p["missing"] == ["build_rate"] for p in data["parts"])
    assert data["line"]["days"] is None and data["line"]["limiting_part"] is None
    assert data["note"].endswith("the line value leaves them out")


def test_shipment_due_on_stock_out_day_counts(client, seeded):  # noqa: F811
    async def ship_on_day_7(session):
        part = await _part_id(session, "AL-XMBR-T1")
        as_of = await session.scalar(select(Inventory.as_of).where(Inventory.part_id == part))
        session.add(Shipment(part_id=part, qty=840, eta=add_production_days(as_of.date(), 7), status="in_transit"))

    _run(_after_approval)
    _run(ship_on_day_7)  # 5,880 / 840 runs out on day 7.0
    xmbr = _parts(_runway(client).json())["Aluminum cross-member"]
    assert xmbr["in_transit_counted"] == [{"qty": 840, "eta_day": 7}]
    assert xmbr["days"] == 8.0


def test_no_confirmed_path_gives_the_note(client, seeded):  # noqa: F811
    data = _runway(client).json()  # seeded state: NorthRiver is not in the map
    assert data["parts"] == [] and data["line"] is None and data["note"] == "no confirmed exposure"
    assert data["revenue_weekly_usd"] is None and data["revenue_counted_once"] is False
    assert _runway(client, vehicle="Zephyr hovercraft").status_code == 404


def test_runway_needs_auth(anon_client):
    assert anon_client.get("/api/erp/runway", params={"vehicle": "T1 pickup", "site": "NorthRiver"}).status_code == 401
