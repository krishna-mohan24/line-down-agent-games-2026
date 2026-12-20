"""Model-call records for the AI Activity screen (BL-006, docs/api-contracts.md)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

MAX_BATCH = 100


class ModelCallIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, protected_namespaces=())

    id: uuid.UUID  # chosen by the sender: sending the same call twice stores it once
    purpose: str = Field(min_length=1, max_length=60)
    model: str = Field(min_length=1, max_length=120)
    route: str = Field(min_length=1, max_length=60)
    reason: str = Field(min_length=1, max_length=300)
    escalated: bool = False
    input_tokens: int = Field(ge=0, le=10_000_000)
    output_tokens: int = Field(ge=0, le=10_000_000)
    latency_ms: int = Field(ge=0, le=3_600_000)
    cost_usd: float = Field(ge=0, le=1_000)
    baseline_cost_usd: float = Field(ge=0, le=1_000)


class ActivityBatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    session_id: str = Field(min_length=1, max_length=200)
    message_id: str = Field(min_length=1, max_length=200)
    calls: list[ModelCallIn] = Field(min_length=1, max_length=MAX_BATCH)


class ActivityStored(BaseModel):
    stored: int  # calls newly stored; a repeated call id is not counted


class ModelCallOut(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    id: uuid.UUID
    message_id: str
    purpose: str
    model: str
    route: str
    reason: str
    escalated: bool
    input_tokens: int
    output_tokens: int
    latency_ms: int
    cost_usd: float
    baseline_cost_usd: float
    created_at: datetime


class ActivityTotals(BaseModel):
    calls: int
    input_tokens: int
    output_tokens: int
    latency_ms: int  # the calls' times added up; calls that ran side by side count each
    cost_usd: float
    baseline_cost_usd: float  # the same tokens priced at the strong model
    saving_usd: float
    saving_pct: float | None  # null when the baseline is 0 (nothing to compare)
    estimated: bool = True  # list-price estimates, not a bill


class ActivityPage(BaseModel):
    items: list[ModelCallOut]
    totals: ActivityTotals  # over the whole session, not just this page
    next_cursor: str | None
