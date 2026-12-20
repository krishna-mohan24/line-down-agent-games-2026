"""Document upload and link-proposal models (BL-003, docs/api-contracts.md)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.graph import NodeKind

Mime = Literal["image/png", "image/jpeg", "application/pdf"]


class UploadResult(BaseModel):
    id: uuid.UUID
    filename: str | None
    mime: Mime
    page_count: int
    deduplicated: bool


class DocumentMeta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str | None
    mime: Mime
    page_count: int | None
    created_at: datetime


class Candidate(BaseModel):
    id: uuid.UUID
    name: str = Field(min_length=1, max_length=300)
    kind: NodeKind


class ProposalIn(BaseModel):
    page_no: int | None = Field(default=None, ge=1, le=5)
    kind: Literal["supplies", "supplies_part", "used_in"]
    src_raw: str | None = Field(default=None, max_length=500)
    dst_raw: str | None = Field(default=None, max_length=500)
    part_raw: str | None = Field(default=None, max_length=500)
    material: str | None = Field(default=None, max_length=500)
    src_id: uuid.UUID | None = None
    dst_id: uuid.UUID | None = None
    part_id: uuid.UUID | None = None
    status: Literal["proposed", "needs_clarification"] = "proposed"
    candidates: list[Candidate] = Field(default_factory=list, max_length=10)
    evidence_quote: str | None = Field(default=None, max_length=2000)
    # [ymin, xmin, ymax, xmax] normalized to 0-1000, or null when only the quote is known
    evidence_box: list[Annotated[int, Field(ge=0, le=1000)]] | None = Field(default=None, min_length=4, max_length=4)
    confidence: float | None = Field(default=None, ge=0, le=1)
    extracted_by_model: str | None = Field(default=None, max_length=100)


class ProposalBatch(BaseModel):
    items: list[ProposalIn] = Field(min_length=1, max_length=50)


class ProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    page_no: int | None
    kind: str | None
    src_raw: str | None
    dst_raw: str | None
    part_raw: str | None
    material: str | None
    src_id: uuid.UUID | None
    dst_id: uuid.UUID | None
    part_id: uuid.UUID | None
    status: Literal["proposed", "needs_clarification", "approved", "rejected"]
    candidates: list | None
    evidence_quote: str | None
    evidence_box: list | None
    confidence: float | None
    extracted_by_model: str | None
    decided_by: str | None
    decided_at: datetime | None
    created_at: datetime


class ProposalList(BaseModel):
    items: list[ProposalOut]


class DocumentProposals(BaseModel):
    document_id: uuid.UUID
    items: list[ProposalOut]
