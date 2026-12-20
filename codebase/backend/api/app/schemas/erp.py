"""Runway and revenue-at-risk models (BL-002, docs/api-contracts.md → GET /api/erp/runway)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

Missing = Literal["on_hand", "build_rate", "qty_per_vehicle"]


class Arrival(BaseModel):
    qty: int
    eta_day: int  # production days after the inventory's as_of date


class PartRunway(BaseModel):
    part: str
    part_ref: str | None
    on_hand: int | None
    daily_usage: int | float | None
    in_transit_counted: list[Arrival]
    in_transit_excluded: list[Arrival]
    days: float | None
    missing: list[Missing]


class LineRunway(BaseModel):
    name: str | None  # null only when the vehicle has no production plan and no line was given
    days: float | None
    limiting_part: str | None


class RunwayResponse(BaseModel):
    vehicle: str
    site: str
    unit: Literal["production_days"] = "production_days"
    parts: list[PartRunway]
    line: LineRunway | None
    revenue_weekly_usd: int | float | None
    revenue_counted_once: bool = True
    excludes: Literal["supplier-held stock"] = "supplier-held stock"
    note: str | None
