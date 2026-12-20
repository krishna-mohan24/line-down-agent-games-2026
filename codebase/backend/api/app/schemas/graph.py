"""Exposure and entity-resolution models (BL-001, docs/api-contracts.md)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

NodeKind = Literal["site", "company", "part", "vehicle"]
Verdict = Literal["exposed", "cannot_rule_out", "not_exposed"]


class ExposureRequest(BaseModel):
    site: str = Field(min_length=1, max_length=200)
    vehicle: str | None = Field(default=None, min_length=1, max_length=200)
    max_depth: int = Field(default=6, ge=1, le=6)


SiteMatch = Literal["exact", "similar", "none"]


class SiteRef(BaseModel):
    query: str
    id: uuid.UUID | None
    name: str | None
    # BR1d: how the name the user gave relates to the map. "exact" = a mapped site has that name (any case);
    # "similar" = matched to `name` by similarity; "none" = no site in the map (no confirmed links, BR1a).
    match: SiteMatch = "none"
    # "none": the nearest site names (may be empty); "similar": the other close names. Offered, never resolved to.
    candidates: list[str] = []


class VehicleRef(BaseModel):
    id: uuid.UUID
    name: str


class PathNode(BaseModel):
    id: uuid.UUID
    kind: NodeKind
    name: str


class PathLink(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: uuid.UUID = Field(alias="from")
    to: uuid.UUID
    kind: Literal["supplies", "supplies_part", "used_in"]
    material: str | None
    source: Literal["erp", "seed", "document"]
    source_ref: str | None
    proposal_id: uuid.UUID | None


class ExposurePath(BaseModel):
    nodes: list[PathNode]
    links: list[PathLink]


class Unknown(BaseModel):
    id: uuid.UUID
    name: str
    reason: str = "no upstream records"
    # Where the supplier sits and how urgent it is (BL-009, BR1c). All null for a vehicle with no parts recorded.
    tier: int | None = None  # 1 = supplies the part directly
    part: str | None = None  # the part that puts it in the vehicle's tree (the most urgent one)
    tier1: str | None = None  # the tier-1 supplier it sits under (its own name when tier is 1)
    runway_days: float | None = None  # that part's runway; null = "no runway data"
    single_source: bool | None = None  # the part has exactly one confirmed supplier


class CheckedVehicle(BaseModel):
    id: uuid.UUID
    name: str
    verdict: Verdict


class ExposureResponse(BaseModel):
    site: SiteRef
    vehicle: VehicleRef | None
    verdict: Verdict
    paths: list[ExposurePath]
    unknowns: list[Unknown]  # the shortlist, most urgent first (at most SHORTLIST_SIZE)
    unknowns_total: int  # how many suppliers have no upstream records; `unknowns` is the complete list only if equal
    checked_vehicles: list[CheckedVehicle]


class UnknownsPage(BaseModel):
    total: int
    offset: int
    items: list[Unknown]
    next_offset: int | None


class Match(BaseModel):
    id: uuid.UUID
    name: str
    external_ref: str | None  # ERP id / part number
    score: float


class Resolution(BaseModel):
    q: str
    matches: list[Match]


class ResolveResponse(BaseModel):
    items: list[Resolution]
