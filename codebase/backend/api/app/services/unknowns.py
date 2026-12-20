"""Suppliers with no upstream records: ranked, counted and paged (BL-009; product BR1c, C9, C3).

The verdict is untouched (graph.py). This module only orders what the verdict found, so a long list stays usable:
- order: lowest runway of the part it supplies first (the BL-002 rule, `runway.part_runways`); then tier-1 before
  deeper tiers; then a part with a single confirmed supplier; then name. A supplier with no runway data (no ERP
  rows for its part) sorts after every supplier that has one;
- a supplier that reaches the vehicle in several ways is ranked by its most urgent way;
- a vehicle with no parts recorded (BR1b) has no part or runway, so it sorts last;
- the shortlist is SHORTLIST_SIZE long and the response always carries the total, so it is never mistaken for the
  complete list (C9). The limit, the order and the page never change the verdict.
"""

from __future__ import annotations

import csv
import io
import uuid

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.graph import ExposureRequest, ExposureResponse, Unknown, UnknownsPage
from app.services import graph, runway

SHORTLIST_SIZE = 5
PAGE_SIZE = 25
MAX_PAGE_SIZE = 100
_NO_RUNWAY = float("inf")
CSV_COLUMNS = ["name", "tier", "tier_1_supplier", "part", "runway_days", "single_source", "reason"]


async def _names(session: AsyncSession, ids: set) -> dict:
    if not ids:
        return {}
    q = text("SELECT id, name FROM nodes WHERE id = ANY(:ids)").bindparams(
        bindparam("ids", type_=ARRAY(UUID(as_uuid=True)))
    )
    return {r.id: r.name for r in (await session.execute(q, {"ids": list(ids)})).all()}


async def _single_source(session: AsyncSession, part_ids: set) -> set:
    """Parts with exactly one confirmed supplier."""
    if not part_ids:
        return set()
    q = text(
        "SELECT dst_id FROM edges WHERE kind = 'supplies_part' AND dst_id = ANY(:ids) "
        "GROUP BY dst_id HAVING count(*) = 1"
    ).bindparams(bindparam("ids", type_=ARRAY(UUID(as_uuid=True))))
    return {r.dst_id for r in (await session.execute(q, {"ids": list(part_ids)})).all()}


def _sort_key(u: Unknown) -> tuple:
    return (
        0 if u.tier is not None else 1,  # no part recorded: last
        u.runway_days if u.runway_days is not None else _NO_RUNWAY,
        u.tier if u.tier is not None else 99,
        0 if u.single_source else 1,
        u.name.casefold(),
        str(u.id),
    )


async def ranked(session: AsyncSession, req: ExposureRequest) -> tuple[ExposureResponse, list[Unknown]]:
    """The exposure answer and the full ranked list of suppliers with no upstream records."""
    response, occurrences = await graph.trace_with_occurrences(session, req)
    no_parts = [u for u in response.unknowns if u.reason == graph.NO_PARTS]
    if not occurrences:
        return response, sorted(no_parts, key=_sort_key)

    names = await _names(session, {o.part_id for o in occurrences} | {o.tier1_id for o in occurrences})
    single = await _single_source(session, {o.part_id for o in occurrences})

    # Runway of each part, per vehicle (a part's runway depends on the vehicle's line).
    days: dict[tuple, float | None] = {}
    for vehicle_id in {o.vehicle_id for o in occurrences}:
        part_ids = list(dict.fromkeys(o.part_id for o in occurrences if o.vehicle_id == vehicle_id))
        plan = await runway._plan(session, vehicle_id, None)
        line_name = plan.line if plan else None
        for part_id, pr in await runway.part_runways(session, vehicle_id, part_ids, plan, line_name):
            days[(vehicle_id, part_id)] = pr.days

    best: dict[uuid.UUID, Unknown] = {}
    for o in occurrences:
        u = Unknown(
            id=o.id, name=o.name, tier=o.tier, part=names.get(o.part_id), tier1=names.get(o.tier1_id),
            runway_days=days.get((o.vehicle_id, o.part_id)), single_source=o.part_id in single,
        )
        if o.id not in best or _sort_key(u) < _sort_key(best[o.id]):
            best[o.id] = u
    full = sorted(best.values(), key=_sort_key) + sorted(no_parts, key=_sort_key)
    return response, full


async def exposure(session: AsyncSession, req: ExposureRequest) -> ExposureResponse:
    """The exposure answer with the shortlist and the total (BR1c)."""
    response, full = await ranked(session, req)
    response.unknowns = full[:SHORTLIST_SIZE]
    response.unknowns_total = len(full)
    return response


async def page(session: AsyncSession, req: ExposureRequest, offset: int, limit: int) -> UnknownsPage:
    _, full = await ranked(session, req)
    items = full[offset : offset + limit]
    nxt = offset + limit
    return UnknownsPage(total=len(full), offset=offset, items=items, next_offset=nxt if nxt < len(full) else None)


def _safe(value: object) -> str:
    """A spreadsheet runs a cell that starts with = + - @ (or a tab or return) as a formula: defuse it."""
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


async def to_csv(session: AsyncSession, req: ExposureRequest) -> str:
    """Every supplier with no upstream records, not only the shortlist."""
    _, full = await ranked(session, req)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for u in full:
        writer.writerow([
            _safe(u.name), u.tier if u.tier is not None else "", _safe(u.tier1), _safe(u.part),
            u.runway_days if u.runway_days is not None else "no runway data",
            "" if u.single_source is None else ("yes" if u.single_source else "no"), _safe(u.reason),
        ])
    return out.getvalue()
