"""Draft notices to suppliers (BL-004; ADR 005, 007). Nothing here, or anywhere in the API, sends anything (C1).

- Creation re-checks, with the graph exposure service (vehicle = every vehicle), that the supplier sits on a confirmed
  path from `site` to a vehicle. The model's claim is not trusted (F7). A site that matches no site node has no path.
- Idempotent on `idempotency_key`: same key returns the existing draft (200); the unique key decides a concurrent race.
- Approval is a person's click: draft -> approved once, atomically (`409 already_approved` after that).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from ag_common.models import ContractClause, Node, NoticeDraft
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.schemas.contracts import Notice, NoticeClause, NoticeCreate, SupplierRef
from app.schemas.graph import ExposureRequest
from app.services import graph
from app.services.contracts import contract_for

LABEL_DRAFT = "draft: needs approval"
LABEL_APPROVED = "approved: not sent"


async def _supplier_on_confirmed_path(session: AsyncSession, supplier_id: uuid.UUID, site: str) -> bool:
    exposure = await graph.trace_exposure(session, ExposureRequest(site=site))
    return any(n.id == supplier_id and n.kind == "company" for p in exposure.paths for n in p.nodes)


async def _to_notices(session: AsyncSession, rows: list[NoticeDraft]) -> list[Notice]:
    if not rows:
        return []
    suppliers = {
        n.id: n
        for n in (await session.scalars(select(Node).where(Node.id.in_({r.supplier_id for r in rows})))).all()
    }
    clause_ids = {c for r in rows for c in r.clause_ids}
    clauses = {
        c.id: c for c in (await session.scalars(select(ContractClause).where(ContractClause.id.in_(clause_ids)))).all()
    }
    return [
        Notice(
            id=r.id,
            session_id=r.session_id,
            site=r.site,
            supplier=SupplierRef(id=r.supplier_id, name=suppliers[r.supplier_id].name),
            body=r.body,
            clauses=[
                NoticeClause(clause_no=clauses[c].clause_no, heading=clauses[c].heading)
                for c in r.clause_ids
                if c in clauses
            ],
            status=r.status,
            label=LABEL_APPROVED if r.status == "approved" else LABEL_DRAFT,
            approved_at=r.approved_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


async def _existing(session: AsyncSession, key: str) -> NoticeDraft | None:
    return await session.scalar(select(NoticeDraft).where(NoticeDraft.idempotency_key == key))


async def create(session: AsyncSession, data: NoticeCreate) -> tuple[Notice, bool]:
    """Returns the notice and whether it was created now (201) or already existed (200)."""
    if (row := await _existing(session, data.idempotency_key)) is not None:
        return (await _to_notices(session, [row]))[0], False

    if not await _supplier_on_confirmed_path(session, data.supplier_id, data.site):
        raise ApiError(
            422,
            f"That supplier is not on a confirmed path from '{data.site}' to a vehicle, so no notice can be drafted.",
            code="supplier_not_on_confirmed_path",
        )

    contract = await contract_for(session, data.supplier_id)
    wanted = list(dict.fromkeys(data.clause_nos))  # keep the order, drop repeats
    found = {}
    if contract is not None:
        found = {
            c.clause_no: c
            for c in (
                await session.scalars(
                    select(ContractClause).where(
                        ContractClause.contract_id == contract.id, ContractClause.clause_no.in_(wanted)
                    )
                )
            ).all()
        }
    missing = [n for n in wanted if n not in found]
    if missing:
        raise ApiError(422, f"No clause {', '.join(missing)} in the supplier's terms.", code="unknown_clause")

    row = NoticeDraft(
        session_id=data.session_id,
        supplier_id=data.supplier_id,
        site=data.site,
        body=data.body,
        clause_ids=[found[n].id for n in wanted],
        status="draft",
        idempotency_key=data.idempotency_key,
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError:
        # A concurrent request with the same key won the unique index: return its draft.
        await session.rollback()
        row = await _existing(session, data.idempotency_key)
        if row is None:
            raise
        return (await _to_notices(session, [row]))[0], False
    await session.refresh(row)
    return (await _to_notices(session, [row]))[0], True


async def list_for_session(session: AsyncSession, session_id: str) -> list[Notice]:
    rows = (
        await session.scalars(
            select(NoticeDraft)
            .where(NoticeDraft.session_id == session_id)
            .order_by(NoticeDraft.created_at, NoticeDraft.id)
        )
    ).all()
    return await _to_notices(session, list(rows))


async def approve(session: AsyncSession, notice_id: str) -> Notice:
    try:
        nid = uuid.UUID(notice_id)
    except ValueError:
        raise ApiError(404, "Notice not found.", code="notice_not_found") from None
    # One atomic UPDATE: two clicks at once cannot both succeed.
    updated = await session.scalar(
        update(NoticeDraft)
        .where(NoticeDraft.id == nid, NoticeDraft.status == "draft")
        .values(status="approved", approved_at=datetime.now(UTC))
        .returning(NoticeDraft.id)
    )
    await session.commit()
    row = await session.get(NoticeDraft, nid, populate_existing=True)
    if row is None:
        raise ApiError(404, "Notice not found.", code="notice_not_found")
    if updated is None:
        raise ApiError(409, "This notice is already approved.", code="already_approved")
    return (await _to_notices(session, [row]))[0]
