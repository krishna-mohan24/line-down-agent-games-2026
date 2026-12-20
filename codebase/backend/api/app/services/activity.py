"""Model-call records (BL-006): stored in one batch per turn, listed per session with totals over all of them.

Totals come from SQL over the whole session, so paging never changes them. The cost and the all-strong baseline are
the sender's estimates (list prices); this service only adds them up and never prices anything itself.
"""

from __future__ import annotations

from ag_common.models import ModelCall
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.schemas.activity import ActivityBatch, ActivityPage, ActivityTotals, ModelCallOut


async def store(session: AsyncSession, batch: ActivityBatch) -> int:
    rows = [
        {
            "id": c.id,
            "session_id": batch.session_id,
            "message_id": batch.message_id,
            **c.model_dump(exclude={"id"}),
        }
        for c in batch.calls
    ]
    result = await session.execute(insert(ModelCall).values(rows).on_conflict_do_nothing(index_elements=["id"]))
    await session.commit()
    return result.rowcount or 0


def _offset(cursor: str | None) -> int:
    if cursor is None:
        return 0
    if not cursor.isdigit() or len(cursor) > 7:
        raise ApiError(422, "The cursor is not one this API returned.", code="invalid_cursor")
    return int(cursor)


async def list_for_session(session: AsyncSession, session_id: str, cursor: str | None, limit: int) -> ActivityPage:
    offset = _offset(cursor)
    rows = (
        await session.scalars(
            select(ModelCall)
            .where(ModelCall.session_id == session_id)
            .order_by(ModelCall.seq)
            .offset(offset)
            .limit(limit + 1)
        )
    ).all()
    more = len(rows) > limit
    agg = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(ModelCall.input_tokens), 0),
                func.coalesce(func.sum(ModelCall.output_tokens), 0),
                func.coalesce(func.sum(ModelCall.latency_ms), 0),
                func.coalesce(func.sum(ModelCall.cost_usd), 0),
                func.coalesce(func.sum(ModelCall.baseline_cost_usd), 0),
            ).where(ModelCall.session_id == session_id)
        )
    ).one()
    calls, tin, tout, latency, cost, baseline = agg
    cost, baseline = float(cost), float(baseline)
    totals = ActivityTotals(
        calls=calls,
        input_tokens=int(tin),
        output_tokens=int(tout),
        latency_ms=int(latency),
        cost_usd=round(cost, 6),
        baseline_cost_usd=round(baseline, 6),
        saving_usd=round(baseline - cost, 6),
        saving_pct=round((baseline - cost) / baseline * 100, 1) if baseline > 0 else None,
    )
    items = [
        ModelCallOut.model_validate(
            {**{c: getattr(r, c) for c in ModelCallOut.model_fields if c not in ("cost_usd", "baseline_cost_usd")},
             "cost_usd": float(r.cost_usd), "baseline_cost_usd": float(r.baseline_cost_usd)}
        )
        for r in rows[:limit]
    ]
    return ActivityPage(items=items, totals=totals, next_cursor=str(offset + limit) if more else None)
