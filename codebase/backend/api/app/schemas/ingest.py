"""Request models for the data-ingest routes (ADR 018): domain data enters only through these, never from code."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.contracts import TOPICS

NodeKind = Literal["site", "company", "part", "vehicle"]
# `document` is deliberately absent: a link from a document is created only by a person's approval (BR3).
IngestSource = Literal["erp", "seed"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NodeIn(_Strict):
    kind: NodeKind
    external_ref: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=300)
    upstream_known: bool | None = None
    attrs: dict[str, Any] = Field(default_factory=dict)


class EdgeIn(_Strict):
    src: str = Field(min_length=1, description="external_ref of the source node")
    dst: str = Field(min_length=1, description="external_ref of the destination node")
    kind: Literal["supplies", "supplies_part", "used_in"]
    material: str | None = None
    qty: Decimal | None = None
    source: IngestSource
    source_ref: str = Field(min_length=1, max_length=500, description="The record this link comes from (ADR 017)")


class GraphIngest(_Strict):
    nodes: list[NodeIn] = Field(default_factory=list, max_length=5000)
    edges: list[EdgeIn] = Field(default_factory=list, max_length=20000)


class PlanIn(_Strict):
    vehicle: str = Field(min_length=1, description="external_ref of the vehicle node")
    line: str = Field(min_length=1, max_length=200)
    daily_build_rate: int = Field(ge=0)
    weekly_revenue_usd: Decimal = Field(ge=0)


class InventoryIn(_Strict):
    part: str = Field(min_length=1, description="external_ref of the part node")
    location: str = Field(min_length=1, max_length=200)
    on_hand_qty: int = Field(ge=0)
    as_of: datetime | None = Field(default=None, description="Defaults to the time of the request")


class ShipmentIn(_Strict):
    part: str = Field(min_length=1, description="external_ref of the part node")
    qty: int = Field(ge=0)
    eta: date
    status: str = Field(min_length=1, max_length=50)


class ErpIngest(_Strict):
    production_plans: list[PlanIn] = Field(default_factory=list, max_length=5000)
    inventory: list[InventoryIn] = Field(default_factory=list, max_length=20000)
    shipments: list[ShipmentIn] = Field(default_factory=list, max_length=20000)


class ContractIn(_Strict):
    title: str = Field(min_length=1, max_length=300)
    version: str = Field(min_length=1, max_length=100)
    effective_date: date | None = None


class ClauseIn(_Strict):
    clause_no: str = Field(min_length=1, max_length=50)
    heading: str = Field(min_length=1, max_length=300)
    topics: list[str] = Field(default_factory=list)
    body: str = Field(min_length=1, max_length=20000)

    @field_validator("topics")
    @classmethod
    def _known_topics(cls, value: list[str]) -> list[str]:
        bad = sorted(set(value) - set(TOPICS))
        if bad:
            raise ValueError("unknown topic: " + ", ".join(bad) + "; allowed: " + ", ".join(TOPICS))
        return value


class TermsIngest(_Strict):
    """One set of standard purchase terms and the suppliers (company external_refs) it governs."""

    contract: ContractIn
    clauses: list[ClauseIn] = Field(min_length=1, max_length=200)
    supplier_refs: list[str] = Field(default_factory=list, max_length=500)


class IngestCounts(BaseModel):
    counts: dict[str, int]
