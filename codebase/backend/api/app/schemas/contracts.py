"""Clause lookup and notice drafts (BL-004, docs/api-contracts.md)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TOPICS = ("notification", "recovery", "force_majeure", "cover", "payment", "warranty", "confidentiality", "termination")
Match = Literal["topics", "semantic", "none"]


class ContractRef(BaseModel):
    id: uuid.UUID
    title: str
    version: str


class Clause(BaseModel):
    clause_no: str
    heading: str
    topics: list[str]
    body: str
    score: float | None = None


class ClauseLookup(BaseModel):
    contract: ContractRef | None  # null only when the supplier has no terms on file
    match: Match
    items: list[Clause]


class NoticeCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    session_id: str = Field(min_length=1, max_length=200)
    site: str = Field(min_length=1, max_length=200)
    supplier_id: uuid.UUID
    clause_nos: list[str] = Field(min_length=1, max_length=10)
    body: str = Field(min_length=1, max_length=4000)
    idempotency_key: str = Field(min_length=1, max_length=200)


class SupplierRef(BaseModel):
    id: uuid.UUID
    name: str


class NoticeClause(BaseModel):
    clause_no: str
    heading: str


class Notice(BaseModel):
    id: uuid.UUID
    session_id: str
    site: str
    supplier: SupplierRef
    body: str
    clauses: list[NoticeClause]
    status: Literal["draft", "approved"]
    label: str
    approved_at: datetime | None
    created_at: datetime


class NoticeList(BaseModel):
    items: list[Notice]
