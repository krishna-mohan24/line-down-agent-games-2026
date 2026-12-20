"""Domain data in through the API (ADR 018). Nothing here knows any client's data: callers send it.

Both functions are idempotent and run in the caller's transaction (the caller commits):
- graph: nodes upsert on (kind, external_ref); edges on (src_id, dst_id, kind, coalesce(material, '')), and only while
  the existing edge is not `source = 'document'`, so a link a person approved is never overwritten. Nothing is deleted.
- erp: production plans upsert on (vehicle_id, line); inventory on (part_id, location). Shipments have no natural key
  (architecture: id, part_id, qty, eta, status), so the payload's shipments for a part replace that part's open rows.
- terms: the contract upserts on (title, version) and its clauses on (contract, clause_no); a clause whose wording
  changed loses its embedding (the next semantic lookup embeds it again). The listed suppliers are linked to the
  contract. Nothing is deleted, and no embedding service is called here.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from ag_common.models import Contract, ContractClause, Edge, Inventory, Node, ProductionPlan, Shipment
from sqlalchemy import delete, func, literal_column, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.ingest import ErpIngest, GraphIngest, TermsIngest

log = logging.getLogger("app.services.ingest")


class UnknownReference(ValueError):
    """A payload row names an external_ref that no node has."""


async def _resolve(session: AsyncSession, refs: set[str], kinds: tuple[str, ...] | None = None) -> dict[str, Any]:
    """external_ref -> node id. A ref that matches more than one node (same ref, different kinds) is ambiguous."""
    if not refs:
        return {}
    query = select(Node.external_ref, Node.id, Node.kind).where(Node.external_ref.in_(refs))
    if kinds:
        query = query.where(Node.kind.in_(kinds))
    found: dict[str, Any] = {}
    for ref, node_id, _kind in (await session.execute(query)).all():
        if ref in found:
            raise UnknownReference(f"external_ref {ref!r} matches more than one node; make it unique")
        found[ref] = node_id
    missing = sorted(refs - found.keys())
    if missing:
        raise UnknownReference("unknown external_ref: " + ", ".join(missing))
    return found


async def ingest_graph(session: AsyncSession, payload: GraphIngest) -> dict[str, int]:
    for n in payload.nodes:
        stmt = insert(Node).values(
            kind=n.kind, external_ref=n.external_ref, name=n.name, upstream_known=n.upstream_known, attrs=n.attrs
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[Node.kind, Node.external_ref],
            set_={
                "name": stmt.excluded.name,
                "upstream_known": stmt.excluded.upstream_known,
                "attrs": stmt.excluded.attrs,
            },
        )
        await session.execute(stmt)
    await session.flush()

    ids = await _resolve(session, {r for e in payload.edges for r in (e.src, e.dst)})
    for e in payload.edges:
        stmt = insert(Edge).values(
            src_id=ids[e.src],
            dst_id=ids[e.dst],
            kind=e.kind,
            material=e.material,
            qty=e.qty,
            source=e.source,
            source_ref=e.source_ref,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[Edge.src_id, Edge.dst_id, Edge.kind, func.coalesce(Edge.material, literal_column("''"))],
            set_={"qty": stmt.excluded.qty, "source": stmt.excluded.source, "source_ref": stmt.excluded.source_ref},
            where=Edge.source != "document",  # a link a person approved from a document is never overwritten
        )
        await session.execute(stmt)
    counts = {"nodes": len(payload.nodes), "edges": len(payload.edges)}
    log.info("graph ingested", extra=counts)
    return counts


async def ingest_erp(session: AsyncSession, payload: ErpIngest, now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    ids = await _resolve(session, {p.vehicle for p in payload.production_plans}, ("vehicle",))
    part_refs = {i.part for i in payload.inventory} | {s.part for s in payload.shipments}
    ids.update(await _resolve(session, part_refs, ("part",)))

    for p in payload.production_plans:
        stmt = insert(ProductionPlan).values(
            vehicle_id=ids[p.vehicle],
            line=p.line,
            daily_build_rate=p.daily_build_rate,
            weekly_revenue_usd=p.weekly_revenue_usd,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[ProductionPlan.vehicle_id, ProductionPlan.line],
            set_={
                "daily_build_rate": stmt.excluded.daily_build_rate,
                "weekly_revenue_usd": stmt.excluded.weekly_revenue_usd,
            },
        )
        await session.execute(stmt)

    for i in payload.inventory:
        stmt = insert(Inventory).values(
            part_id=ids[i.part], location=i.location, on_hand_qty=i.on_hand_qty, as_of=i.as_of or now
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[Inventory.part_id, Inventory.location],
            set_={"on_hand_qty": stmt.excluded.on_hand_qty, "as_of": stmt.excluded.as_of},
        )
        await session.execute(stmt)

    shipment_parts = {ids[s.part] for s in payload.shipments}
    if shipment_parts:
        await session.execute(delete(Shipment).where(Shipment.part_id.in_(shipment_parts)))
    for s in payload.shipments:
        session.add(Shipment(part_id=ids[s.part], qty=s.qty, eta=s.eta, status=s.status))
    await session.flush()

    counts = {
        "production_plans": len(payload.production_plans),
        "inventory": len(payload.inventory),
        "shipments": len(payload.shipments),
    }
    log.info("erp data ingested", extra=counts)
    return counts


async def ingest_terms(session: AsyncSession, payload: TermsIngest) -> dict[str, int]:
    meta = payload.contract
    supplier_ids = await _resolve(session, set(payload.supplier_refs), ("company",))  # raises before any write
    contract = await session.scalar(
        select(Contract).where(Contract.title == meta.title, Contract.version == meta.version)
    )
    if contract is None:
        contract = Contract(title=meta.title, version=meta.version, effective_date=meta.effective_date)
        session.add(contract)
    else:
        contract.effective_date = meta.effective_date
    await session.flush()
    existing = {
        c.clause_no: c
        for c in (await session.scalars(select(ContractClause).where(ContractClause.contract_id == contract.id))).all()
    }
    changed = 0
    for item in payload.clauses:
        clause = existing.get(item.clause_no)
        if clause is None:
            session.add(
                ContractClause(
                    contract_id=contract.id,
                    clause_no=item.clause_no,
                    heading=item.heading,
                    body=item.body,
                    topics=list(item.topics),
                )
            )
            changed += 1
        elif (clause.heading, clause.body, list(clause.topics)) != (item.heading, item.body, list(item.topics)):
            if (clause.heading, clause.body) != (item.heading, item.body):
                clause.embedding = None  # the wording changed: embed it again on the next semantic lookup
            clause.heading, clause.body, clause.topics = item.heading, item.body, list(item.topics)
            changed += 1
    if supplier_ids:
        await session.execute(
            update(Node).where(Node.id.in_(supplier_ids.values())).values(terms_contract_id=contract.id)
        )
    await session.flush()
    log.info("ingest_terms", extra={"clauses": len(payload.clauses), "changed": changed})
    return {"contracts": 1, "clauses": len(payload.clauses), "clauses_changed": changed, "suppliers": len(supplier_ids)}
