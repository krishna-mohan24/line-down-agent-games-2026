"""Test-only sample domain: a small made-up supplier map that the tests load through the same ingest service the API
uses (ADR 018). It lives in tests/ because no data may live in the application code; real data arrives through
`POST /api/ingest/*` (scripts/load_dataset.py)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.schemas.ingest import ErpIngest, GraphIngest
from app.services.ingest import ingest_erp, ingest_graph

GRAPH = {
    "nodes": [
        {"kind": "vehicle", "external_ref": "VEH-T1", "name": "T1 pickup", "attrs": {"avg_price_usd": 50000}},
        {"kind": "vehicle", "external_ref": "VEH-C3", "name": "C3 crossover", "attrs": {"avg_price_usd": 40000}},
        {
            "kind": "company",
            "external_ref": "SUP-BRIGHTLINE",
            "name": "Brightline Stamping",
            "upstream_known": False,
            "attrs": {"tier": 1},
        },
        {
            "kind": "company",
            "external_ref": "SUP-CORVAN",
            "name": "Corvan Castings",
            "upstream_known": False,
            "attrs": {"tier": 1},
        },
        {
            "kind": "company",
            "external_ref": "SUP-HALVORSEN",
            "name": "Halvorsen Glass",
            "upstream_known": True,
            "attrs": {"tier": 1},
        },
        {
            "kind": "company",
            "external_ref": "SUP-PINECREST",
            "name": "Pinecrest Plastics",
            "upstream_known": True,
            "attrs": {"tier": 1},
        },
        {
            "kind": "company",
            "external_ref": "SUP-SANDPOINT",
            "name": "Sandpoint Silica",
            "upstream_known": True,
            "attrs": {"tier": 2},
        },
        {
            "kind": "company",
            "external_ref": "SUP-LAKEVIEW",
            "name": "Lakeview Resins",
            "upstream_known": True,
            "attrs": {"tier": 2},
        },
        {"kind": "part", "external_ref": "AL-HOOD-T1", "name": "Aluminum hood"},
        {"kind": "part", "external_ref": "AL-XMBR-T1", "name": "Aluminum cross-member"},
        {"kind": "part", "external_ref": "GL-WS-T1", "name": "Windshield (T1)"},
        {"kind": "part", "external_ref": "GL-WS-C3", "name": "Windshield (C3)"},
        {"kind": "part", "external_ref": "PP-FASCIA-C3", "name": "Front fascia (C3)"},
    ],
    "edges": [
        {
            "src": "SUP-SANDPOINT",
            "dst": "SUP-HALVORSEN",
            "kind": "supplies",
            "material": "silica sand",
            "source": "seed",
            "source_ref": "Sub-tier declaration HG-2026-01",
        },
        {
            "src": "SUP-LAKEVIEW",
            "dst": "SUP-PINECREST",
            "kind": "supplies",
            "material": "polypropylene resin",
            "source": "seed",
            "source_ref": "Sub-tier declaration PP-2026-02",
        },
        {
            "src": "SUP-BRIGHTLINE",
            "dst": "AL-HOOD-T1",
            "kind": "supplies_part",
            "source": "erp",
            "source_ref": "ERP sourcing record SR-1042",
        },
        {
            "src": "SUP-CORVAN",
            "dst": "AL-XMBR-T1",
            "kind": "supplies_part",
            "source": "erp",
            "source_ref": "ERP sourcing record SR-1043",
        },
        {
            "src": "SUP-HALVORSEN",
            "dst": "GL-WS-T1",
            "kind": "supplies_part",
            "source": "erp",
            "source_ref": "ERP sourcing record SR-1044",
        },
        {
            "src": "SUP-HALVORSEN",
            "dst": "GL-WS-C3",
            "kind": "supplies_part",
            "source": "erp",
            "source_ref": "ERP sourcing record SR-2051",
        },
        {
            "src": "SUP-PINECREST",
            "dst": "PP-FASCIA-C3",
            "kind": "supplies_part",
            "source": "erp",
            "source_ref": "ERP sourcing record SR-2052",
        },
        {
            "src": "AL-HOOD-T1",
            "dst": "VEH-T1",
            "kind": "used_in",
            "qty": 1,
            "source": "erp",
            "source_ref": "BOM T1-2026 line 14",
        },
        {
            "src": "AL-XMBR-T1",
            "dst": "VEH-T1",
            "kind": "used_in",
            "qty": 1,
            "source": "erp",
            "source_ref": "BOM T1-2026 line 22",
        },
        {
            "src": "GL-WS-T1",
            "dst": "VEH-T1",
            "kind": "used_in",
            "qty": 1,
            "source": "erp",
            "source_ref": "BOM T1-2026 line 31",
        },
        {
            "src": "GL-WS-C3",
            "dst": "VEH-C3",
            "kind": "used_in",
            "qty": 1,
            "source": "erp",
            "source_ref": "BOM C3-2026 line 9",
        },
        {
            "src": "PP-FASCIA-C3",
            "dst": "VEH-C3",
            "kind": "used_in",
            "qty": 1,
            "source": "erp",
            "source_ref": "BOM C3-2026 line 12",
        },
    ],
}

ERP = {
    "production_plans": [
        {"vehicle": "VEH-T1", "line": "Dearborn", "daily_build_rate": 840, "weekly_revenue_usd": "210000000.00"},
        {"vehicle": "VEH-C3", "line": "Riverside", "daily_build_rate": 600, "weekly_revenue_usd": "120000000.00"},
    ],
    "inventory": [
        {"part": "AL-HOOD-T1", "location": "Dearborn", "on_hand_qty": 4200},
        {"part": "AL-XMBR-T1", "location": "Dearborn", "on_hand_qty": 5880},
        {"part": "GL-WS-T1", "location": "Dearborn", "on_hand_qty": 10080},
        {"part": "GL-WS-C3", "location": "Riverside", "on_hand_qty": 9000},
        {"part": "PP-FASCIA-C3", "location": "Riverside", "on_hand_qty": 7200},
    ],
    "shipments": [
        {"part": "AL-HOOD-T1", "qty": 840, "eta_production_days": 2, "status": "in_transit"},
        {"part": "AL-HOOD-T1", "qty": 1680, "eta_production_days": 9, "status": "in_transit"},
    ],
}


def add_production_days(start: date, days: int) -> date:
    current, remaining = start, days
    while remaining > 0:
        current += timedelta(days=1)
        if current.weekday() < 5:
            remaining -= 1
    return current


async def seed_domain(session, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    erp = {
        **ERP,
        "shipments": [
            {
                "part": s["part"],
                "qty": s["qty"],
                "status": s["status"],
                "eta": add_production_days(now.date(), s["eta_production_days"]),
            }
            for s in ERP["shipments"]
        ],
    }
    counts = await ingest_graph(session, GraphIngest(**GRAPH))
    counts |= await ingest_erp(session, ErpIngest(**erp), now)
    return counts
