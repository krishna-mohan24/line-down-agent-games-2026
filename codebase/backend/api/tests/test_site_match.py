"""How the named site relates to the map: exact, similar or none (BL-010, BR1d, t34). Needs Postgres.

Every name is invented by the test. The verdict rule is unchanged by the match state.
"""

import pytest
from ag_common.models import Edge, Node

from tests.support import clear_domain as _clear_domain
from tests.support import run as _run


def _edge(src, dst, kind, qty=None):
    return Edge(src_id=src.id, dst_id=dst.id, kind=kind, qty=qty, source="seed", source_ref="TEST site match")


async def _map(session) -> None:
    """Site Plant Alpha supplies Supplier One, which supplies Part A of Vehicle V (a confirmed path); Supplier Two
    has no upstream records. Plant Beta is a second site with no links."""
    veh = Node(kind="vehicle", name="Vehicle V", external_ref="V")
    part = Node(kind="part", name="Part A", external_ref="P-A")
    s1 = Node(kind="company", name="Supplier One", upstream_known=True)
    s2 = Node(kind="company", name="Supplier Two")
    alpha = Node(kind="site", name="Plant Alpha")
    beta = Node(kind="site", name="Plant Beta")
    session.add_all([veh, part, s1, s2, alpha, beta])
    await session.flush()
    session.add_all([_edge(part, veh, "used_in", 1), _edge(s1, part, "supplies_part"),
                     _edge(s2, part, "supplies_part"), _edge(alpha, s1, "supplies")])


@pytest.fixture()
def mapped(migrated_db):
    _run(_clear_domain)
    _run(_map)
    yield
    _run(_clear_domain)


def _site(client, name):
    r = client.post("/api/graph/exposure", json={"site": name, "vehicle": "Vehicle V"})
    assert r.status_code == 200, r.text
    return r.json()


def test_exact_name_in_any_case(client, mapped):
    for query in ("Plant Alpha", "plant alpha", "  PLANT ALPHA "):
        data = _site(client, query)
        assert data["site"]["match"] == "exact" and data["site"]["name"] == "Plant Alpha"
        assert data["site"]["candidates"] == []
        assert data["verdict"] == "exposed"


def test_a_close_name_is_matched_and_stated(client, mapped):
    data = _site(client, "Plant Alpa")
    assert data["site"]["match"] == "similar" and data["site"]["name"] == "Plant Alpha"
    assert data["site"]["query"] == "Plant Alpa"
    assert data["verdict"] == "exposed"  # the match is used, as before; it is now said out loud


def test_a_name_that_matches_nothing_has_no_site_and_offers_the_nearest(client, mapped):
    data = _site(client, "Alp")
    assert data["site"]["id"] is None and data["site"]["match"] == "none"
    assert data["site"]["candidates"] == ["Plant Alpha"]  # below the match threshold, offered, never used
    assert data["paths"] == [] and data["verdict"] == "cannot_rule_out"


def test_no_candidates_when_nothing_is_close(client, mapped):
    data = _site(client, "Zzzzzz")
    assert data["site"]["match"] == "none" and data["site"]["candidates"] == []


def test_the_match_state_never_changes_the_verdict_rule(client, mapped):
    # Not in the map: no confirmed path, a supplier with no records, so "cannot rule it out", never "not exposed".
    assert _site(client, "Alp")["verdict"] == "cannot_rule_out"
    # In the map but with no link to the vehicle: same rule.
    beta = _site(client, "Plant Beta")
    assert beta["site"]["match"] == "exact" and beta["verdict"] == "cannot_rule_out"


def test_a_name_between_two_sites_is_offered_not_hidden(client, mapped):
    data = _site(client, "Plant")  # close to both sites: the best is used, the other is listed
    assert data["site"]["match"] == "similar"
    assert len(data["site"]["candidates"]) == 1
