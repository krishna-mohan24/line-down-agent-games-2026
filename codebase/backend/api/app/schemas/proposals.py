"""A person's decisions on proposed links (BL-005, docs/api-contracts.md)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Decision = Literal["approve", "reject"]
Result = Literal[
    "approved", "rejected", "already_decided", "already_in_map", "needs_resolution", "invalid_resolution", "not_found"
]


class Resolution(BaseModel):
    part_id: uuid.UUID


class DecisionItem(BaseModel):
    proposal_id: uuid.UUID
    decision: Decision
    resolution: Resolution | None = None
    # The person ticked "this document lists all of <supplier>'s suppliers" (only honoured on an approval).
    upstream_complete: bool = False


class DecisionBatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    decided_by: str = Field(min_length=1, max_length=80)
    items: list[DecisionItem] = Field(min_length=1, max_length=50)

    @field_validator("decided_by")
    @classmethod
    def _printable(cls, v: str) -> str:
        if not v.isprintable():
            raise ValueError("must not contain control characters")
        return v


class DecisionResult(BaseModel):
    proposal_id: uuid.UUID
    result: Result
    status: str | None = None  # the proposal's status after this call
    edge_id: uuid.UUID | None = None  # the link now in the map (approved, or already there)
    created_nodes: list[str] = Field(default_factory=list)  # names of map nodes this approval created


class DecisionResponse(BaseModel):
    items: list[DecisionResult]
    counts: dict[str, int]
