"""Production runway and revenue at risk (BL-002; product BR5, BR6, F4). A rule, never a model's estimate.

- Affected parts: the vehicle's parts on a confirmed path from the site (the BL-001 exposure service).
- Per part: daily usage = parts per vehicle (`used_in.qty`) x the line's daily build rate. Stock is simulated in
  production days (Monday to Friday) from the inventory's `as_of` date: a shipment's ETA becomes the number of weekdays
  after `as_of`; it counts if it arrives no later than the production day the part runs out (one due on the stock-out
  day counts), and then extends the runway. Runway = (on hand + counted in transit) / daily usage, one decimal.
- Missing on hand, build rate (or a build rate of 0) or parts per vehicle: `days: null` and `missing`, no estimate (F4).
  The line value is the smallest computed part runway; `note` names the parts it could not include.
- Revenue at risk is the line's weekly revenue, once per vehicle whatever the number of paths (BR6); `null` when the
  site has no confirmed path to the vehicle (nothing is at risk on the record) or no production plan is found.
- Inventory is read at the location named like the line (`inventory.location` = `production_plans.line`).
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.erp import Arrival, LineRunway, PartRunway, RunwayResponse
from app.schemas.graph import ExposureRequest
from app.services import graph

NO_EXPOSURE = "no confirmed exposure"


def production_days_between(start: date, end: date) -> int:
    """Weekdays in (start, end]; negative when `end` is before `start` (an overdue shipment)."""
    if end <= start:
        return -sum(1 for i in range((start - end).days) if (end + timedelta(days=i + 1)).weekday() < 5)
    return sum(1 for i in range((end - start).days) if (start + timedelta(days=i + 1)).weekday() < 5)


def simulate(on_hand: int, daily_usage: Fraction, arrivals: list[Arrival]) -> tuple[float, list, list]:
    """Runway in production days, and the arrivals counted and excluded (BR5)."""
    stock = Fraction(on_hand)
    runway = stock / daily_usage
    counted, excluded = [], []
    for a in sorted(arrivals, key=lambda a: a.eta_day):
        if a.eta_day <= math.ceil(runway):  # arrives before, or on the day, the part runs out
            stock += a.qty
            runway = stock / daily_usage
            counted.append(a)
        else:
            excluded.append(a)
    days = float(Decimal(runway.numerator) / Decimal(runway.denominator))
    return float(Decimal(str(days)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)), counted, excluded


def _number(value: Fraction | Decimal) -> int | float:
    return int(value) if value == int(value) else float(value)


async def _plan(session: AsyncSession, vehicle_id, line: str | None):
    rows = (
        await session.execute(
            text(
                "SELECT line, daily_build_rate, weekly_revenue_usd FROM production_plans "
                "WHERE vehicle_id = :v ORDER BY line"
            ),
            {"v": vehicle_id},
        )
    ).all()
    if line is None:
        return rows[0] if rows else None
    return next((r for r in rows if r.line.casefold() == line.strip().casefold()), None)


async def part_runways(session: AsyncSession, vehicle_id, part_ids: list, plan, line_name: str | None) -> list:
    """(part id, PartRunway) for each part, in the order given. The one runway rule (BR5), shared by the runway
    answer and the ranking of suppliers with no records (BL-009)."""
    build_rate = plan.daily_build_rate if plan and plan.daily_build_rate > 0 else None

    ids = bindparam("ids", type_=ARRAY(UUID(as_uuid=True)))
    parts = (
        await session.execute(
            text(
                "SELECT n.id, n.name, n.external_ref, e.qty FROM nodes n "
                "LEFT JOIN edges e ON e.src_id = n.id AND e.dst_id = :v AND e.kind = 'used_in' "
                "WHERE n.id = ANY(:ids)"
            ).bindparams(ids),
            {"ids": part_ids, "v": vehicle_id},
        )
    ).all()
    stock = {
        r.part_id: r
        for r in (
            await session.execute(
                text(
                    "SELECT part_id, on_hand_qty, as_of FROM inventory "
                    "WHERE part_id = ANY(:ids) AND lower(location) = lower(:line)"
                ).bindparams(ids),
                {"ids": part_ids, "line": line_name or ""},
            )
        ).all()
    }
    shipments: dict = {}
    for r in (
        await session.execute(
            text("SELECT part_id, qty, eta FROM shipments WHERE part_id = ANY(:ids) AND status = 'in_transit'")
            .bindparams(ids),
            {"ids": part_ids},
        )
    ).all():
        shipments.setdefault(r.part_id, []).append(r)

    order = {pid: i for i, pid in enumerate(part_ids)}
    out: list[tuple] = []
    for p in sorted(parts, key=lambda p: order[p.id]):
        inv = stock.get(p.id)
        missing = [m for m, ok in (("on_hand", inv), ("build_rate", build_rate), ("qty_per_vehicle", p.qty)) if not ok]
        usage = Fraction(Decimal(p.qty)) * build_rate if build_rate and p.qty else None
        arrivals = []
        if inv:
            as_of = inv.as_of.date()
            arrivals = [
                Arrival(qty=s.qty, eta_day=production_days_between(as_of, s.eta)) for s in shipments.get(p.id, [])
            ]
        if missing or not usage:
            days, counted, excluded = None, [], []  # no estimate (F4): arrivals aren't sorted without a stock-out day
        else:
            days, counted, excluded = simulate(inv.on_hand_qty, usage, arrivals)
        out.append((p.id, PartRunway(part=p.name, part_ref=p.external_ref, on_hand=inv.on_hand_qty if inv else None,
                              daily_usage=_number(usage) if usage else None, in_transit_counted=counted,
                              in_transit_excluded=excluded, days=days, missing=missing)))
    return out


async def runway(session: AsyncSession, vehicle: str, site: str, line: str | None) -> RunwayResponse:
    exposure = await graph.trace_exposure(session, ExposureRequest(site=site, vehicle=vehicle))
    vehicle_ref = exposure.vehicle
    assert vehicle_ref is not None  # a named vehicle resolves or raises 404/422

    # The part is the node just before the vehicle on each path (site -> ... -> part -> vehicle).
    part_ids = list(dict.fromkeys(p.nodes[-2].id for p in exposure.paths if p.links[-1].kind == "used_in"))
    if not part_ids:
        return RunwayResponse(vehicle=vehicle_ref.name, site=site, parts=[], line=None, revenue_weekly_usd=None,
                              revenue_counted_once=False, note=NO_EXPOSURE)

    plan = await _plan(session, vehicle_ref.id, line)
    line_name = plan.line if plan else line
    out = [pr for _, pr in await part_runways(session, vehicle_ref.id, part_ids, plan, line_name)]

    computed = [p for p in out if p.days is not None]
    limiting = min(computed, key=lambda p: p.days) if computed else None
    gaps = [p.part for p in out if p.days is None]
    pronoun = "it" if len(gaps) == 1 else "them"
    note = None
    if gaps:
        note = f"runway not computed for {', '.join(gaps)} (missing data); the line value leaves {pronoun} out"
    return RunwayResponse(
        vehicle=vehicle_ref.name,
        site=site,
        parts=out,
        line=LineRunway(name=line_name, days=limiting.days if limiting else None,
                        limiting_part=limiting.part if limiting else None),
        revenue_weekly_usd=_number(plan.weekly_revenue_usd) if plan else None,
        note=note,
    )
