"""Exposure over the confirmed supplier map (BL-001; product BR1, BR1a, BR2, C3, C6; architecture.md → Exposure query).

The verdict is a rule here, never a model's call:
- `exposed`: at least one confirmed path from the site up to the vehicle;
- `cannot_rule_out`: no path, but a company in the vehicle's supply tree has no upstream records;
- `not_exposed`: neither, and the vehicle has parts recorded; a vehicle with none is `cannot_rule_out` (BR1b).

Name resolution never guesses (C6):
- matches are `pg_trgm` similarity >= 0.3, top 5 per name, of one node kind;
- site: the best `kind='site'` match, or none; an unmatched site has no confirmed links (BR1a): never `exposed`;
- vehicle: a unique case-insensitive exact name wins; else a single match, or a top score that beats the second by at
  least `CLEAR_LEAD` (0.1); else `422 ambiguous_vehicle` with the candidates; no match is
  `404 vehicle_not_found` with up to 3 nearest names (any similarity > 0) as candidates.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Text, bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.schemas.graph import (
    CheckedVehicle,
    ExposurePath,
    ExposureRequest,
    ExposureResponse,
    Match,
    PathLink,
    PathNode,
    Resolution,
    SiteRef,
    Unknown,
    VehicleRef,
)

MIN_SIMILARITY = 0.3
TOP_N = 5
CLEAR_LEAD = 0.1
NEAREST_ON_404 = 3
NO_PARTS = "no parts recorded for this vehicle"
_SEVERITY = {"exposed": 2, "cannot_rule_out": 1, "not_exposed": 0}

# Parts are also matched on their part number (`external_ref`), which documents cite: an exact
# case-insensitive part number scores 1.0, else the better of the name and part-number similarity counts.
# `%` uses the GIN trigram index (threshold pg_trgm.similarity_threshold, default 0.3); the explicit similarity
# check keeps the rule at MIN_SIMILARITY whatever that setting is.
_RESOLVE_SQL = text(
    """
    SELECT q.ord, m.id, m.name, m.external_ref, m.score
    FROM unnest(:qs) WITH ORDINALITY AS q(q, ord)
    CROSS JOIN LATERAL (
        SELECT c.id, c.name, c.external_ref, c.score
        FROM (
            SELECT n.id, n.name, n.external_ref,
                   CASE WHEN n.kind = 'part' AND lower(n.external_ref) = lower(q.q) THEN 1.0
                        WHEN n.kind = 'part' THEN greatest(similarity(n.name, q.q),
                                                           similarity(coalesce(n.external_ref, ''), q.q))
                        ELSE similarity(n.name, q.q) END AS score
            FROM nodes n
            WHERE n.kind = :kind
              AND (n.name % q.q
                   OR (n.kind = 'part' AND (n.external_ref % q.q OR lower(n.external_ref) = lower(q.q))))
        ) c
        WHERE c.score >= :min_score
        ORDER BY c.score DESC, c.name
        LIMIT :top_n
    ) m
    ORDER BY q.ord, m.score DESC, m.name
    """
).bindparams(bindparam("qs", type_=ARRAY(Text)))

# One query for every vehicle checked: walk upward over confirmed edges (only confirmed links live in `edges`) from
# each vehicle's parts, depth-capped, never revisiting a node on the same path. Keep only the rows the verdict needs:
# paths that reach the site, companies with no upstream records, and one marker row per vehicle that has parts.
_EXPOSURE_SQL = text(
    """
    WITH RECURSIVE up(root, node_id, path, links, depth) AS (
        SELECT e.dst_id, e.src_id, ARRAY[e.dst_id, e.src_id], ARRAY[e.id], 1
        FROM edges e
        WHERE e.kind = 'used_in' AND e.dst_id = ANY(:vehicle_ids)
      UNION ALL
        SELECT up.root, e.src_id, up.path || e.src_id, up.links || e.id, up.depth + 1
        FROM up
        JOIN edges e ON e.dst_id = up.node_id AND e.kind IN ('supplies_part', 'supplies')
        WHERE up.depth < :max_depth AND e.src_id <> ALL(up.path)
    )
    SELECT up.root, up.node_id, up.path, up.links, (up.node_id = :site_id) IS TRUE AS hit, FALSE AS has_parts
    FROM up JOIN nodes n ON n.id = up.node_id
    WHERE up.node_id = :site_id OR (n.kind = 'company' AND n.upstream_known IS NOT TRUE)
    UNION ALL
    -- one marker per vehicle with parts (BR1b)
    SELECT DISTINCT up.root, NULL::uuid, NULL::uuid[], NULL::uuid[], FALSE, TRUE FROM up WHERE up.depth = 1
    """
).bindparams(bindparam("vehicle_ids", type_=ARRAY(UUID(as_uuid=True))), bindparam("site_id", type_=UUID(as_uuid=True)))


async def resolve(session: AsyncSession, kind: str, names: list[str]) -> list[Resolution]:
    """Top matches per name, in the order the names were given."""
    rows = (
        await session.execute(
            _RESOLVE_SQL, {"qs": names, "kind": kind, "min_score": MIN_SIMILARITY, "top_n": TOP_N}
        )
    ).all()
    out = [Resolution(q=q, matches=[]) for q in names]
    for ord_, id_, name, external_ref, score in rows:
        out[ord_ - 1].matches.append(Match(id=id_, name=name, external_ref=external_ref, score=round(float(score), 3)))
    return out


async def _resolve_vehicle(session: AsyncSession, name: str) -> VehicleRef:
    matches = (await resolve(session, "vehicle", [name]))[0].matches
    if not matches:
        raise ApiError(
            404,
            f"No vehicle matches '{name}'.",
            code="vehicle_not_found",
            details={"candidates": await _nearest_vehicles(session, name)},
        )
    exact = [m for m in matches if m.name.casefold() == name.strip().casefold()]
    if len(exact) == 1:
        return VehicleRef(id=exact[0].id, name=exact[0].name)
    if len(matches) == 1 or matches[0].score - matches[1].score >= CLEAR_LEAD:
        return VehicleRef(id=matches[0].id, name=matches[0].name)
    raise ApiError(
        422,
        f"'{name}' matches more than one vehicle. Say which one.",
        code="ambiguous_vehicle",
        details={"candidates": [{"id": str(m.id), "name": m.name} for m in matches]},
    )


async def _nearest(session: AsyncSession, kind: str, name: str) -> list:
    """Up to 3 closest names of one kind, even below MIN_SIMILARITY: offered to the user, never resolved to."""
    return (
        await session.execute(
            text(
                "SELECT id, name FROM nodes WHERE kind = :kind AND similarity(name, :q) > 0 "
                "ORDER BY similarity(name, :q) DESC, name LIMIT :n"
            ),
            {"kind": kind, "q": name, "n": NEAREST_ON_404},
        )
    ).all()


async def _nearest_vehicles(session: AsyncSession, name: str) -> list[dict]:
    return [{"id": str(r.id), "name": r.name} for r in await _nearest(session, "vehicle", name)]


async def _resolve_site(session: AsyncSession, query: str) -> SiteRef:
    """The site the user named (BR1a, BR1d). An exact name wins; else the best match at MIN_SIMILARITY (stated as
    "similar", with the other close names); else no site, with the nearest names. The verdict rule is unchanged."""
    matches = (await resolve(session, "site", [query]))[0].matches
    if not matches:
        near = await _nearest(session, "site", query)
        return SiteRef(query=query, id=None, name=None, match="none", candidates=[r.name for r in near])
    exact = [m for m in matches if m.name.casefold() == query.strip().casefold()]
    chosen = exact[0] if exact else matches[0]
    others = [m.name for m in matches if m.id != chosen.id][:NEAREST_ON_404]
    return SiteRef(query=query, id=chosen.id, name=chosen.name, match="exact" if exact else "similar",
                   candidates=[] if exact else others)


async def _all_vehicles(session: AsyncSession) -> list[VehicleRef]:
    rows = (await session.execute(text("SELECT id, name FROM nodes WHERE kind = 'vehicle' ORDER BY name"))).all()
    return [VehicleRef(id=r.id, name=r.name) for r in rows]


async def _hydrate(session: AsyncSession, node_ids: set, edge_ids: set) -> tuple[dict, dict]:
    nodes: dict[uuid.UUID, Any] = {}
    edges: dict[uuid.UUID, Any] = {}
    if node_ids:
        q = text("SELECT id, kind, name FROM nodes WHERE id = ANY(:ids)").bindparams(
            bindparam("ids", type_=ARRAY(UUID(as_uuid=True)))
        )
        nodes = {r.id: r for r in (await session.execute(q, {"ids": list(node_ids)})).all()}
    if edge_ids:
        q = text(
            "SELECT id, src_id, dst_id, kind, material, source, source_ref, proposal_id FROM edges WHERE id = ANY(:ids)"
        ).bindparams(bindparam("ids", type_=ARRAY(UUID(as_uuid=True))))
        edges = {r.id: r for r in (await session.execute(q, {"ids": list(edge_ids)})).all()}
    return nodes, edges


@dataclass
class UnknownOccurrence:
    """One way a supplier with no upstream records sits in a vehicle's tree (a supplier can have several)."""

    id: uuid.UUID
    name: str
    vehicle_id: uuid.UUID
    tier: int
    part_id: uuid.UUID
    tier1_id: uuid.UUID


async def trace_exposure(session: AsyncSession, req: ExposureRequest) -> ExposureResponse:
    """The exposure answer with every supplier that has no upstream records, by name (unranked, no limit)."""
    response, _ = await trace_with_occurrences(session, req)
    return response


async def trace_with_occurrences(
    session: AsyncSession, req: ExposureRequest
) -> tuple[ExposureResponse, list[UnknownOccurrence]]:
    site = await _resolve_site(session, req.site)

    vehicle = await _resolve_vehicle(session, req.vehicle) if req.vehicle is not None else None
    vehicles = [vehicle] if vehicle else await _all_vehicles(session)

    rows = (
        await session.execute(
            _EXPOSURE_SQL,
            {"vehicle_ids": [v.id for v in vehicles], "site_id": site.id, "max_depth": req.max_depth},
        )
    ).all()

    has_parts = {r.root for r in rows if r.has_parts}
    rows = [r for r in rows if not r.has_parts]
    hits = [r for r in rows if r.hit]
    unknown_by_root: dict[uuid.UUID, set[uuid.UUID]] = {}
    occurrences: list[UnknownOccurrence] = []
    for r in rows:
        if not r.hit:
            unknown_by_root.setdefault(r.root, set()).add(r.node_id)
            # path = [vehicle, part, tier-1 supplier, ... , this supplier]
            occurrences.append(UnknownOccurrence(id=r.node_id, name="", vehicle_id=r.root, tier=len(r.path) - 2,
                                                 part_id=r.path[1], tier1_id=r.path[2]))

    node_ids = {n for r in hits for n in r.path} | {n for ids in unknown_by_root.values() for n in ids}
    node_ids |= {o.part_id for o in occurrences} | {o.tier1_id for o in occurrences}
    nodes, edges = await _hydrate(session, node_ids, {e for r in hits for e in r.links})

    paths = []
    for r in hits:
        # The CTE walks vehicle -> site; the answer reads site -> vehicle.
        path_nodes = [PathNode(id=n, kind=nodes[n].kind, name=nodes[n].name) for n in reversed(r.path)]
        links = [
            PathLink(**{"from": e.src_id}, to=e.dst_id, kind=e.kind, material=e.material, source=e.source,
                     source_ref=e.source_ref, proposal_id=e.proposal_id)
            for e in (edges[i] for i in reversed(r.links))
        ]
        paths.append(ExposurePath(nodes=path_nodes, links=links))
    paths.sort(key=lambda p: [n.name for n in p.nodes] + [link.material or "" for link in p.links])

    roots_hit = {r.root for r in hits}
    checked = []
    for v in vehicles:
        if v.id not in has_parts:
            verdict = "cannot_rule_out"  # BR1b: no parts recorded is missing data, never "not exposed" (C3)
        elif v.id in roots_hit:
            verdict = "exposed"
        elif unknown_by_root.get(v.id):
            verdict = "cannot_rule_out"
        else:
            verdict = "not_exposed"
        checked.append(CheckedVehicle(id=v.id, name=v.name, verdict=verdict))

    for o in occurrences:
        o.name = nodes[o.id].name
    unknown_ids = {n for ids in unknown_by_root.values() for n in ids}
    unknowns = [Unknown(id=n, name=nodes[n].name) for n in unknown_ids]
    unknowns += [Unknown(id=v.id, name=v.name, reason=NO_PARTS) for v in vehicles if v.id not in has_parts]
    unknowns.sort(key=lambda u: u.name)
    top = max((c.verdict for c in checked), key=_SEVERITY.__getitem__, default="not_exposed")
    response = ExposureResponse(site=site, vehicle=vehicle, verdict=top, paths=paths, unknowns=unknowns,
                                unknowns_total=len(unknowns), checked_vehicles=checked)
    return response, occurrences
