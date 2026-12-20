"""A person's decisions on proposed links (BL-005; ADR 007, 018). The only way a document link enters `edges`.

- One batch is one transaction. Each item gets its own result; only a malformed body fails the batch (422).
- A decision needs an open proposal (`proposed` or `needs_clarification`); a repeat is `already_decided`. The proposal
  row is locked while it is read, so two clicks at once cannot both write an edge.
- A `needs_clarification` item is approved only with `resolution.part_id` chosen from its stored candidates (C6).
  The part is kept on the proposal as provenance; edges have no part column, so it does not change a verdict.
- A company the document names that the map lacks becomes a `site` node named as written (or reuses a node with the
  same name, ignoring case). The result lists the names it created.
- `upstream_complete` marks the downstream company's upstream as known, only when ticked and only on an approval (C3).
- Nothing here calls a model or sends anything, and no agent tool reaches this module.
"""

from __future__ import annotations

import logging
import uuid
from collections import Counter
from datetime import UTC, datetime

from ag_common.models import EDGE_KINDS, Edge, LinkProposal, Node
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.proposals import DecisionBatch, DecisionItem, DecisionResponse, DecisionResult
from app.services.documents import UNDECIDED

log = logging.getLogger(__name__)

NAMEABLE = ("site", "company")  # kinds a document's company name may reuse


class _Incomplete(Exception):
    """The proposal cannot become a link as stored (a name or the kind is missing, or the name is ambiguous)."""


def _part_candidates(proposal: LinkProposal) -> set[uuid.UUID]:
    out: set[uuid.UUID] = set()
    for c in proposal.candidates or []:
        if isinstance(c, dict) and c.get("kind") == "part":
            try:
                out.add(uuid.UUID(str(c.get("id"))))
            except ValueError:
                continue
    return out


async def _node_for(
    session: AsyncSession, proposal: LinkProposal, role: str, node_id: uuid.UUID | None, raw: str | None
) -> tuple[Node, bool]:
    """The map node for one end of the link, and whether it was created now."""
    if node_id is not None:
        node = await session.get(Node, node_id)
        if node is not None:
            return node, False
    name = (raw or "").strip()
    if not name:
        raise _Incomplete
    rows = (
        await session.scalars(
            select(Node)
            .where(func.lower(Node.name) == name.lower(), Node.kind.in_(NAMEABLE))
            .order_by(Node.kind, Node.id)
        )
    ).all()
    if len(rows) == 1:
        return rows[0], False
    if rows:
        raise _Incomplete  # two nodes share the name: a person must settle which one
    node = Node(
        kind="site",
        name=name,
        external_ref=f"DOC-{str(proposal.id)[:8]}-{role}",
        attrs={"created_from_proposal": str(proposal.id)},
    )
    session.add(node)
    await session.flush()
    return node, True


async def _approve(
    session: AsyncSession, proposal: LinkProposal, item: DecisionItem, decided_by: str, now: datetime
) -> DecisionResult:
    pid, status = proposal.id, proposal.status  # read now: a rolled-back savepoint expires the row
    chosen = item.resolution.part_id if item.resolution else None
    if chosen is not None and chosen not in _part_candidates(proposal):
        return DecisionResult(proposal_id=pid, result="invalid_resolution", status=status)
    if status == "needs_clarification" and chosen is None:
        return DecisionResult(proposal_id=pid, result="needs_resolution", status=status)
    if proposal.kind not in EDGE_KINDS:
        return DecisionResult(proposal_id=pid, result="needs_resolution", status=status)

    try:
        async with session.begin_nested():  # a half-done approval (a created node) never survives an early return
            src, src_new = await _node_for(session, proposal, "src", proposal.src_id, proposal.src_raw)
            dst, dst_new = await _node_for(session, proposal, "dst", proposal.dst_id, proposal.dst_raw)
            inserted = await session.scalar(
                insert(Edge)
                .values(
                    src_id=src.id,
                    dst_id=dst.id,
                    kind=proposal.kind,
                    material=proposal.material,
                    source="document",
                    source_ref=None,
                    proposal_id=pid,
                    confirmed_by=decided_by,
                    confirmed_at=now,
                )
                .on_conflict_do_nothing()
                .returning(Edge.id)
            )
            edge_id = inserted
            result = "approved"
            if inserted is None:
                result = "already_in_map"
                edge_id = await session.scalar(
                    select(Edge.id).where(
                        Edge.src_id == src.id,
                        Edge.dst_id == dst.id,
                        Edge.kind == proposal.kind,
                        func.coalesce(Edge.material, "") == (proposal.material or ""),
                    )
                )
            if item.upstream_complete and dst.kind == "company":
                await session.execute(update(Node).where(Node.id == dst.id).values(upstream_known=True))
            proposal.src_id, proposal.dst_id = src.id, dst.id
            if chosen is not None:
                proposal.part_id = chosen
            proposal.status, proposal.decided_by, proposal.decided_at = "approved", decided_by, now
            await session.flush()
    except _Incomplete:
        return DecisionResult(proposal_id=pid, result="needs_resolution", status=status)

    created = [n.name for n, new in ((src, src_new), (dst, dst_new)) if new]
    return DecisionResult(proposal_id=pid, result=result, status="approved", edge_id=edge_id, created_nodes=created)


async def decide(session: AsyncSession, batch: DecisionBatch) -> DecisionResponse:
    now = datetime.now(UTC)
    results: list[DecisionResult] = []
    for item in batch.items:
        proposal = await session.scalar(
            select(LinkProposal)
            .where(LinkProposal.id == item.proposal_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if proposal is None:
            results.append(DecisionResult(proposal_id=item.proposal_id, result="not_found"))
        elif proposal.status not in UNDECIDED:
            results.append(DecisionResult(proposal_id=proposal.id, result="already_decided", status=proposal.status))
        elif item.decision == "reject":
            proposal.status, proposal.decided_by, proposal.decided_at = "rejected", batch.decided_by, now
            await session.flush()
            results.append(DecisionResult(proposal_id=proposal.id, result="rejected", status="rejected"))
        else:
            results.append(await _approve(session, proposal, item, batch.decided_by, now))
    await session.commit()
    counts = dict(Counter(r.result for r in results))
    # Counts only: the approver's name and the proposals' text stay out of the log.
    log.info(
        "proposal decisions",
        extra={"items": len(results), "counts": counts, "name_length": len(batch.decided_by)},
    )
    return DecisionResponse(items=results, counts=counts)
