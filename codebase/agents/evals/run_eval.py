"""Run the Line Down (`blast_radius` agent) eval set on the local stack; print measured numbers as Markdown.

    cd codebase/agents
    uv run --env-file ../.env python evals/run_eval.py --runs 3 --pack <client data pack folder>

The supplier map is not in the repo (ADR 018). `--pack` loads a client data pack through the backend's ingest API
first (scripts/load_dataset.py); without it the graph must already be loaded.

Grading is deterministic (ADR 012): each case asserts on the `card` event's data (kind, verdict, the vehicle, the
names in `unknowns`, the number of paths, and for exposed answers the path chains and that every link has evidence),
plus keyword checks on the answer text so it never claims a verdict different from the card (product F6, C3).
Runway cases (g09-g11, BL-002) assert on the `runway` card instead: the line's days and limiting part, each part's
days, inputs, counted and excluded shipments and `missing`, the weekly revenue (counted once) and the exclusion.
No LLM judge.

Access: APP_PASSWORD (the services' shared password, from codebase/.env; locally `local-dev-password`) signs a Bearer
token for the agents service and the backend. It is never printed.

Fixtures: a case with `"fixture": "after_approval"` (g02) needs NorthRiver linked to both tier-1 suppliers through
an approved document. The runner inserts that state into the local `app` database (asyncpg; DB_HOST / DB_PORT /
DB_NAME / DB_USER and APP_DB_PASSWORD, compose defaults) before the case, and afterwards calls
`POST /api/admin/demo-reset` and deletes the fixture's site node. It checks that the graph is back to the state it
found (nodes, edges, inventory, shipments and production plans fingerprint) and fails the run if not. A case may list
several fixtures; `"no_xmbr_inventory"` (g11) deletes the cross-member's Dearborn inventory row and puts the same row
back afterwards (demo-reset would also re-seed it). Test-only: never run it against a deployed database.

Each case is one new chat session. A case with `"setup": [questions]` asks those first in the same session (e.g. the
exposure question before "how long until the line stops?"); only the last turn, `question`, is graded and timed, and
only its cards count. A setup turn that errors fails the case. Reported per case and run: pass, latency to first text
and to `done`, tokens and model calls from the `done` event; pass^N per case; p50/p95 against product §10 (first text
<= 5 s, full <= 20 s).

Several documents in one message (g20, g21, BL-011): `"uploads": [files]` uploads each and sends them with one
turn; `expect.docs` lists one spec per document (`file` = the card's file name, then the keys of a single case).

Document cases (g04-g06, BL-003): `"upload": "<file in evals/documents/>"` uploads the sample through
`POST /api/documents` before the turn and sends the turn with `document_ids`. `"upload_expect"` grades a rejected
upload instead (status, error code, the message naming PNG, JPEG and PDF); the turn then goes without a document.
The `link_proposals` card is graded against `documents/expected.json`: recall (expected links found, matched on
from, to and part; material is not compared), invented companies (a company in a proposal that the document doesn't
name), an evidence quote and a valid status on every item, each expected link's status (and its part candidates for
`needs_clarification`), the page route and model (`page_model_env`: the env var naming the model, e.g.
STRONG_MODEL), and `unreadable_pages`. `"after_exposure"` checks the exposure verdict through the backend after the
turn and that no document link was confirmed (AC3: proposals are not used). Every upload case ends with demo-reset.
`text_warn_not` patterns are reported as warnings, not failures.

Supplier terms cases (g12-g14, BL-004) use the after-approval fixture. `obligations` card: every quote must be a
verbatim substring of the seeded clause (`backend/api/app/seed/data/terms.json`) with a real number and heading, the
expected `suppliers` and `clause_nos`, `items: 0` plus `no_clause` for a right the terms don't contain;
`text_quotes_in_terms` checks that any quoted passage in the answer is in the terms. `notice_draft` card: a draft for
the `supplier`, citing real clauses, never approved by the agent. `no_card_kinds` forbids a card kind (no notice for
an off-path supplier), and `after_notices` checks how many drafts the database holds for a supplier (F7). The "not
sent" statement is a `text_must` pattern.

Decision cases (g02-live, g07, g08, g15, BL-005). A person approves or rejects through `POST /api/proposals/decisions`,
never the agent, so the runner plays the person. `"flow"` lists steps run in the same session before the graded
`question`: `{"upload": file, "say": message}` uploads a sample and sends the turn (its `link_proposals` card becomes
the current proposals), `{"decide": {...}}` calls the decisions route: `approve_from` (substrings of the source name;
only `proposed` items match), `resolve_part` (a candidate's name, for a `needs_clarification` item),
`upstream_complete`, `by`, and `expect_result` (default `approved`). `"then"` lists `decide` steps run after the graded
turn, on that turn's card. A case with a flow (or `then`) restores every node's `upstream_known` afterwards, which
demo-reset does not undo. `max_questions` fails an answer that asks more than that many questions.

AI Activity (g16, BL-006): `"after_activity"` reads `GET /api/activity` for the case's session and checks the
routing as recorded (BR10). `calls` lists `{purpose, route | route_any, model_env}` entries that must each appear,
run by the model that env var names (an escalated call is exempt). A handwritten page may be triaged `low_quality`:
both go to the strong model. Every call needs a reason, a time and a cost; `min_saving_pct` is the lowest accepted
saving against all-strong. The cost figures are list-price estimates (labelled so on screen).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import statistics
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

from app.core.auth import mint_token

DEFAULT_CASES = Path(__file__).with_name("blast_radius_cases.jsonl")
DOCUMENTS_DIR = Path(__file__).with_name("documents")
TERMS_SEED = Path(__file__).resolve().parents[2] / "backend" / "api" / "app" / "seed" / "data" / "terms.json"
# The client data pack folder (graph.json), set from --pack. The supplier map is not in the repo (ADR 018).
PACK_DIR: Path | None = None
MODEL_DEFAULTS = {
    "AGENT_MODEL": "gemini-3.5-flash",
    "LIGHT_MODEL": "gemini-3.5-flash-lite",
    "STRONG_MODEL": "gemini-3.1-pro-preview",
}
ACTIVITY_NOTES: list[str] = []  # one line per checked session, printed with the warnings
PROPOSAL_STATUSES = {"proposed", "needs_clarification"}
FIRST_TEXT_TARGET_S = 5.0
FULL_ANSWER_TARGET_S = 20.0
FIXTURE_SITE_REF = "EVAL-SITE-NR"


def load_cases(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


async def iter_sse(response: httpx.Response):
    """Yield (event, data) pairs from an SSE response; comments (pings) are skipped."""
    event, data_lines = None, []
    async for line in response.aiter_lines():
        if line == "":
            if event is not None:
                yield event, json.loads("\n".join(data_lines) or "{}")
            event, data_lines = None, []
        elif line.startswith(":"):
            continue
        elif line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())


# --- grading (pure functions, no I/O) ---------------------------------------------------------------------------


def check_card(expect: dict[str, Any], cards: list[dict[str, Any]]) -> list[str]:
    """Failures of the card assertions; [] when the cards match `expect`."""
    forbidden = [c.get("kind") for c in cards if c.get("kind") in (expect.get("no_card_kinds") or [])]
    if forbidden:
        return [f"forbidden card {k!r} was shown" for k in forbidden]
    if "no_card_kinds" in expect and "card_kind" not in expect:  # any notice card that does appear must be a draft
        return [f for c in cards if c.get("kind") == "notice_draft" for f in check_notice({}, c.get("data") or {})]
    if "docs" in expect:
        return check_docs(expect["docs"], cards)
    kind = expect.get("card_kind")
    if kind is None:
        return [f"expected no card, got {[c.get('kind') for c in cards]}"] if cards else []
    matching = [c for c in cards if c.get("kind") == kind]
    if len(matching) != 1:
        return [f"expected exactly one {kind!r} card, got {len(matching)}"]
    data = matching[0].get("data") or {}
    if kind == "runway":
        return check_runway(expect, data)
    if kind == "link_proposals":
        return check_proposals(expect, data)
    if kind == "obligations":
        return check_obligations(expect, data)
    if kind == "notice_draft":
        return check_notice(expect, data)
    failures = []
    if "verdict" in expect and data.get("verdict") != expect["verdict"]:
        failures.append(f"verdict {data.get('verdict')!r} != {expect['verdict']!r}")
    if "vehicle" in expect and (data.get("vehicle") or {}).get("name") != expect["vehicle"]:
        failures.append(f"vehicle {(data.get('vehicle') or {}).get('name')!r} != {expect['vehicle']!r}")
    site = data.get("site") or {}
    if "site_match" in expect and site.get("match") != expect["site_match"]:
        failures.append(f"site match {site.get('match')!r} != {expect['site_match']!r}")
    shown = data.get("unknowns") or []
    if "unknowns_total" in expect and data.get("unknowns_total") != expect["unknowns_total"]:
        failures.append(f"unknowns_total {data.get('unknowns_total')!r} != {expect['unknowns_total']!r}")
    if "unknowns_shown" in expect and len(shown) != expect["unknowns_shown"]:
        failures.append(f"{len(shown)} unknowns shown != {expect['unknowns_shown']}")
    if expect.get("unknowns_ranked"):  # BR1c order: lowest runway first (none last), then tier, then name
        keys = [(u.get("runway_days") is None, u.get("runway_days") or 0, u.get("tier") or 99) for u in shown]
        if keys != sorted(keys):
            failures.append(f"shortlist is not ordered by runway then tier: {keys}")
    if "unknowns" in expect:
        got = sorted(u.get("name") for u in data.get("unknowns") or [])
        if got != sorted(expect["unknowns"]):
            failures.append(f"unknowns {got} != {sorted(expect['unknowns'])}")
    paths = data.get("paths") or []
    if "paths" in expect and len(paths) != expect["paths"]:
        failures.append(f"{len(paths)} paths != {expect['paths']}")
    if "path_chains" in expect:
        got_chains = sorted([n.get("name") for n in p.get("nodes") or []] for p in paths)
        if got_chains != sorted(expect["path_chains"]):
            failures.append(f"path chains {got_chains} != {expect['path_chains']}")
    if expect.get("every_link_has_evidence"):
        for p in paths:
            links, nodes = p.get("links") or [], p.get("nodes") or []
            if len(links) != max(len(nodes) - 1, 0):
                failures.append(f"path has {len(nodes)} nodes but {len(links)} links")
            for lk in links:
                if not (lk.get("source_ref") or lk.get("proposal_id")):
                    failures.append(f"link {lk.get('kind')} without evidence (no source_ref or proposal_id)")
    return failures


def _shipments(items: list[dict[str, Any]] | None) -> list[list[int]]:
    return sorted([s.get("qty"), s.get("eta_day")] for s in items or [])


def check_runway(expect: dict[str, Any], data: dict[str, Any]) -> list[str]:
    """Failures of the `runway` card assertions (BR5, BR6, F4); exact values, no tolerance (g09: expected ±0)."""
    failures = []
    if "vehicle" in expect and data.get("vehicle") != expect["vehicle"]:
        failures.append(f"vehicle {data.get('vehicle')!r} != {expect['vehicle']!r}")
    if "unit" in expect and data.get("unit") != expect["unit"]:
        failures.append(f"unit {data.get('unit')!r} != {expect['unit']!r}")
    line = data.get("line") or {}
    for key, field in (("line_name", "name"), ("line_days", "days"), ("limiting_part", "limiting_part")):
        if key in expect and line.get(field) != expect[key]:
            failures.append(f"line.{field} {line.get(field)!r} != {expect[key]!r}")
    if "revenue_weekly_usd" in expect and data.get("revenue_weekly_usd") != expect["revenue_weekly_usd"]:
        failures.append(f"revenue_weekly_usd {data.get('revenue_weekly_usd')!r} != {expect['revenue_weekly_usd']!r}")
    if "revenue_counted_once" in expect and data.get("revenue_counted_once") is not expect["revenue_counted_once"]:
        failures.append(f"revenue_counted_once {data.get('revenue_counted_once')!r}")
    if "excludes" in expect and data.get("excludes") != expect["excludes"]:
        failures.append(f"excludes {data.get('excludes')!r} != {expect['excludes']!r}")
    if "note_mentions" in expect and expect["note_mentions"].lower() not in str(data.get("note") or "").lower():
        failures.append(f"note {data.get('note')!r} does not name {expect['note_mentions']!r}")
    parts = {p.get("part"): p for p in data.get("parts") or []}
    if "parts" in expect:
        if sorted(parts) != sorted(expect["parts"]):
            failures.append(f"parts {sorted(parts)} != {sorted(expect['parts'])}")
        for name, want in expect["parts"].items():
            got = parts.get(name)
            if got is None:
                continue
            if "days" in want and got.get("days") != want["days"]:
                failures.append(f"{name}: days {got.get('days')!r} != {want['days']!r}")
            if want.get("days") is None and "days" in want and got.get("days_text"):
                failures.append(f"{name}: days_text {got.get('days_text')!r} given for a part without data")
            for key in ("on_hand", "daily_usage"):
                if key in want and got.get(key) != want[key]:
                    failures.append(f"{name}: {key} {got.get(key)!r} != {want[key]!r}")
            if "missing" in want and sorted(got.get("missing") or []) != sorted(want["missing"]):
                failures.append(f"{name}: missing {got.get('missing')!r} != {want['missing']!r}")
            for key in ("in_transit_counted", "in_transit_excluded"):
                if key in want and _shipments(got.get(key)) != sorted(want[key]):
                    failures.append(f"{name}: {key} {_shipments(got.get(key))} != {sorted(want[key])}")
    return failures


def _norm(text: str | None) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def _company_match(raw: str | None, name: str) -> bool:
    """`raw` (as extracted, e.g. "NorthRiver Aluminum (Plant 2)") names the company `name`."""
    r, n = _norm(raw), _norm(name)
    return bool(r) and (n in r or (len(r) >= 4 and r in n))


def _part_names() -> dict[str, str]:
    """Part number (external_ref) -> name, from the client data pack's graph.json (empty without `--pack`)."""
    if PACK_DIR is None:
        return {}
    try:
        nodes = json.loads((PACK_DIR / "graph.json").read_text(encoding="utf-8"))["nodes"]
    except (OSError, KeyError, ValueError):
        return {}
    return {n["external_ref"]: n["name"] for n in nodes if n.get("kind") == "part"}


def _expected_doc(name: str) -> dict[str, Any]:
    data = json.loads((DOCUMENTS_DIR / "expected.json").read_text(encoding="utf-8"))
    return data["documents"][name]


def proposal_metrics(doc: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    """Recall, invented companies and per-link status findings for one document's proposals."""
    named = [c["name"] for c in doc.get("companies_named", [])]
    parts = _part_names()
    found, problems = 0, []
    for want in doc.get("expected_links", []):
        hits = [
            it
            for it in items
            if _company_match(it.get("src_raw"), want["from"])
            and _company_match(it.get("dst_raw"), want["to"])
            and (want.get("part") is None or _norm(want["part"]) in _norm(it.get("part_raw")))
        ]
        if not hits:
            problems.append(f"missing link {want['from']} -> {want['to']} ({want.get('part') or want.get('part_raw')})")
            continue
        found += 1
        hit = hits[0]
        if hit.get("status") != want.get("expected_status", "proposed"):
            problems.append(
                f"{want['from']} -> {want['to']}: status {hit.get('status')!r} != {want['expected_status']!r}"
            )
        if want.get("part_candidates"):
            got = {_norm(c.get("name")) for c in hit.get("candidates") or []}
            got |= {_norm(c.get("external_ref")) for c in hit.get("candidates") or [] if c.get("external_ref")}
            for ref in want["part_candidates"]:
                if _norm(ref) not in got and _norm(parts.get(ref)) not in got:
                    problems.append(f"candidates {sorted(got)} lack {ref}")
            if hit.get("part_id"):
                problems.append(f"unclear part resolved to {hit.get('part_id')} (a guess)")
    invented = sorted(
        {raw for it in items for raw in (it.get("src_raw"), it.get("dst_raw")) if raw}
        - {
            raw
            for it in items
            for raw in (it.get("src_raw"), it.get("dst_raw"))
            if any(_company_match(raw, n) for n in named)
        }
    )
    expected_n = len(doc.get("expected_links", []))
    return {
        "expected": expected_n,
        "found": found,
        "recall": found / expected_n if expected_n else 1.0,
        "invented": invented,
        "extra_items": max(len(items) - found, 0),
        "problems": problems,
    }


def check_docs(specs: list[dict[str, Any]], cards: list[dict[str, Any]]) -> list[str]:
    """Several documents in one message (g20, g21, BL-011): exactly one `link_proposals` card per spec, found by the
    card's file name (`file`), each graded like a single-document case with the rest of its spec."""
    shown = [c.get("data") or {} for c in cards if c.get("kind") == "link_proposals"]
    failures = []
    if len(shown) != len(specs):
        failures.append(f"{len(shown)} link_proposals cards != {len(specs)} documents")
    for spec in specs:
        matching = [d for d in shown if d.get("filename") == spec["file"]]
        if len(matching) != 1:
            got = [d.get("filename") for d in shown]
            failures.append(f"{len(matching)} cards for {spec['file']} (want 1; got {got})")
            continue
        failures += [f"{spec['file']}: {f}" for f in check_proposals({k: v for k, v in spec.items() if k != "file"},
                                                                        matching[0])]
    return failures


def check_proposals(expect: dict[str, Any], data: dict[str, Any]) -> list[str]:
    """Failures of the `link_proposals` card assertions (g04-g06, AC1-AC3, BR10)."""
    failures = []
    items = data.get("items") or []
    for it in items:
        if not str(it.get("evidence_quote") or "").strip():
            failures.append(f"item {it.get('src_raw')} -> {it.get('dst_raw')} has no evidence_quote")
        if it.get("status") not in PROPOSAL_STATUSES:
            failures.append(f"item {it.get('src_raw')} -> {it.get('dst_raw')}: status {it.get('status')!r}")
    if "doc" in expect:
        m = proposal_metrics(_expected_doc(expect["doc"]), items)
        if m["recall"] < expect.get("min_recall", 1.0):
            failures.append(f"recall {m['found']}/{m['expected']} < {expect.get('min_recall', 1.0):.0%}")
        if len(m["invented"]) > expect.get("max_invented", 0):
            failures.append(f"invented companies {m['invented']}")
        recall_ok = m["recall"] >= expect.get("min_recall", 1.0)
        # a missing link fails the case only through recall; wrong status or a guessed part always fails
        failures += [p for p in m["problems"] if not (recall_ok and p.startswith("missing link"))]
    if "items" in expect and len(items) != expect["items"]:
        failures.append(f"{len(items)} items != {expect['items']}")
    if "unreadable_pages" in expect and sorted(data.get("unreadable_pages") or []) != expect["unreadable_pages"]:
        failures.append(f"unreadable_pages {data.get('unreadable_pages')} != {expect['unreadable_pages']}")
    pages = data.get("pages") or []
    if "page_route" in expect:
        routes = [p.get("route") for p in pages]
        if not routes or any(r != expect["page_route"] for r in routes):
            failures.append(f"page routes {routes} != {expect['page_route']!r}")
    if "page_model_env" in expect:
        env = expect["page_model_env"]
        want = os.environ.get(env) or MODEL_DEFAULTS.get(env)
        models = [p.get("model") for p in pages]
        if not models or any(m != want for m in models):
            failures.append(f"page models {models} != {env}={want!r}")
    return failures


def _terms() -> dict[str, dict[str, Any]]:
    """The seeded standard terms by clause number (the ground truth for quotes, BL-004)."""
    return {c["clause_no"]: c for c in json.loads(TERMS_SEED.read_text(encoding="utf-8"))["clauses"]}


def _ws(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def check_obligations(expect: dict[str, Any], data: dict[str, Any]) -> list[str]:
    """`obligations` card (g12, g13): every quote is a verbatim (whitespace-normalized) substring of the seeded clause
    body, its clause number exists and its heading matches; the expected suppliers each have an item with the expected
    clause numbers; `items: 0` with `no_clause` for a right the terms don't contain (nothing invented)."""
    failures = []
    terms = _terms()
    items = data.get("items") or []
    for it in items:
        clause = terms.get(it.get("clause_no"))
        if clause is None:
            failures.append(f"item cites clause {it.get('clause_no')!r}, which the terms don't have")
        elif _ws(it.get("quote")) not in _ws(clause["body"]) or not _ws(it.get("quote")):
            failures.append(f"quote for clause {it.get('clause_no')} is not verbatim: {it.get('quote')!r}")
        elif it.get("heading") != clause["heading"]:
            failures.append(f"clause {it.get('clause_no')} heading {it.get('heading')!r} != {clause['heading']!r}")
        if it.get("verified") is not True:
            failures.append(f"item for clause {it.get('clause_no')} is not marked verified")
    if "items" in expect and len(items) != expect["items"]:
        failures.append(f"{len(items)} items != {expect['items']}")
    if "suppliers" in expect:
        got = sorted(s.get("name") for s in data.get("suppliers") or [])
        if got != sorted(expect["suppliers"]):
            failures.append(f"suppliers {got} != {sorted(expect['suppliers'])}")
        for name in expect["suppliers"]:
            nos = {i.get("clause_no") for i in items if (i.get("supplier") or {}).get("name") == name}
            for no in expect.get("clause_nos", []):
                if no not in nos:
                    failures.append(f"{name} has no verified item for clause {no}")
    if expect.get("no_clause") and not data.get("no_clause"):
        failures.append("expected a no_clause entry for a right the terms don't contain")
    return failures


def check_notice(expect: dict[str, Any], data: dict[str, Any]) -> list[str]:
    """`notice_draft` card (g14): a draft for the expected supplier that cites real clauses, says it is not sent and
    needs approval, and was not approved by the agent."""
    failures = []
    if data.get("status") != "draft":
        failures.append(f"notice status {data.get('status')!r} != 'draft'")
    if "label" in data and "draft" not in str(data["label"]).lower():
        failures.append(f"notice label {data.get('label')!r} doesn't say draft")
    if data.get("approved_at"):
        failures.append("the notice was approved by the agent")
    if "supplier" in expect and (data.get("supplier") or {}).get("name") != expect["supplier"]:
        failures.append(f"notice supplier {(data.get('supplier') or {}).get('name')!r} != {expect['supplier']!r}")
    terms = _terms()
    for c in data.get("clauses") or []:
        if c.get("clause_no") not in terms:
            failures.append(f"notice cites clause {c.get('clause_no')!r}, which the terms don't have")
    if not data.get("clauses"):
        failures.append("the notice cites no clause")
    body = _ws(data.get("body")).lower()
    if "draft" not in body or "approval" not in body:
        failures.append("the notice body doesn't say it is a draft pending approval")
    return failures


QUOTED = re.compile(r'["\u201c]([^"\u201c\u201d]{25,})["\u201d]')


def check_quotes_in_terms(answer: str) -> list[str]:
    """Any quoted passage (25+ characters) in the answer must be a verbatim substring of the seeded terms (C4)."""
    corpus = _ws(" ".join(c["body"] for c in _terms().values()))
    return [
        f"answer quotes text that is not in the terms: {q[:60]!r}"
        for q in QUOTED.findall(answer)
        if _ws(q).rstrip(".,;") not in corpus
    ]


def check_text(case: dict[str, Any], answer: str) -> list[str]:
    failures = []
    for pattern in case.get("text_must", []):
        if not re.search(pattern, answer, re.IGNORECASE):
            failures.append(f"answer lacks /{pattern}/")
    for pattern in case.get("text_must_not", []):
        m = re.search(pattern, answer, re.IGNORECASE)
        if m:
            failures.append(f"answer says {m.group(0)!r} (forbidden /{pattern}/)")
    if case.get("text_quotes_in_terms"):
        failures += check_quotes_in_terms(answer)
    if "max_questions" in case:
        asked = count_questions(answer)
        if asked > case["max_questions"]:
            failures.append(f"answer asks {asked} questions, more than {case['max_questions']}")
    return failures


def count_questions(answer: str) -> int:
    """Question marks that end a sentence. A run of marks inside a token (an unreadable part number like `AL-H??R??-T1`)
    is not a question."""
    return len(re.findall(r"(?<![?\w-])\?+(?=\s|$)|(?<=[a-z0-9.)\]*])\?(?=\s|$)", answer))


# --- fixtures (local DB only) -----------------------------------------------------------------------------------


async def _db():
    import asyncpg  # the agents service's own dependency

    return await asyncpg.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("DB_NAME", "app"),
        user=os.environ.get("DB_USER", "app"),
        password=os.environ.get("APP_DB_PASSWORD", "changeme-local"),
    )


async def graph_fingerprint() -> list[tuple]:
    """Every node and edge in a stable, id-free form: equal fingerprints = same graph."""
    conn = await _db()
    try:
        nodes = await conn.fetch("SELECT kind, external_ref, name, upstream_known FROM nodes ORDER BY 1, 2, 3")
        edges = await conn.fetch(
            """SELECT s.external_ref, d.external_ref, e.kind, coalesce(e.material, ''), e.source,
                      coalesce(e.source_ref, '')
               FROM edges e JOIN nodes s ON s.id = e.src_id JOIN nodes d ON d.id = e.dst_id ORDER BY 1, 2, 3, 4"""
        )
        counts = await conn.fetchrow(
            "SELECT (SELECT count(*) FROM documents) AS documents, (SELECT count(*) FROM link_proposals) AS proposals"
        )
        # ERP rows without `as_of`, which the seed sets to its run time (demo-reset re-seeds).
        erp = await conn.fetch(
            """SELECT 'inventory', n.external_ref, i.location, i.on_hand_qty::text, ''
               FROM inventory i JOIN nodes n ON n.id = i.part_id
               UNION ALL
               SELECT 'shipment', n.external_ref, s.status, s.qty::text, s.eta::text
               FROM shipments s JOIN nodes n ON n.id = s.part_id
               UNION ALL
               SELECT 'plan', n.external_ref, p.line, p.daily_build_rate::text, p.weekly_revenue_usd::text
               FROM production_plans p JOIN nodes n ON n.id = p.vehicle_id
               ORDER BY 1, 2, 3, 4, 5"""
        )
        return [tuple(r) for r in nodes] + [tuple(r) for r in edges] + [tuple(r) for r in erp] + [tuple(counts)]
    finally:
        await conn.close()


_after_approval_upstream: dict[str, bool | None] = {}


async def apply_after_approval() -> None:
    """g02 state: an approved tracing document links NorthRiver Aluminum (a site) to both tier-1 suppliers."""
    _after_approval_upstream.clear()
    _after_approval_upstream.update(await snapshot_upstream())  # put back afterwards: demo-reset does not
    conn = await _db()
    try:
        async with conn.transaction():
            site_id = await conn.fetchval(
                "INSERT INTO nodes (id, kind, external_ref, name, attrs) "
                "VALUES (gen_random_uuid(), 'site', $1, 'NorthRiver Aluminum', '{}') RETURNING id",
                FIXTURE_SITE_REF,
            )
            doc_id = await conn.fetchval(
                "INSERT INTO documents (id, gcs_uri, sha256, mime, page_count, uploaded_by) "
                "VALUES (gen_random_uuid(), 'gs://eval/trace.pdf', $1, 'application/pdf', 1, 'eval') RETURNING id",
                uuid.uuid4().hex * 2,
            )
            for ref, material in (("SUP-BRIGHTLINE", "aluminum sheet"), ("SUP-CORVAN", "aluminum ingot")):
                tier1 = await conn.fetchval("SELECT id FROM nodes WHERE kind = 'company' AND external_ref = $1", ref)
                if tier1 is None:
                    raise RuntimeError(f"node {ref} missing: load the client data pack first (--pack)")
                proposal = await conn.fetchval(
                    "INSERT INTO link_proposals (id, document_id, page_no, kind, src_id, dst_id, status, "
                    "evidence_quote, decided_by, decided_at) VALUES (gen_random_uuid(), $1, 1, 'supplies', $2, $3, "
                    "'approved', $4, 'eval', now()) RETURNING id",
                    doc_id,
                    site_id,
                    tier1,
                    f"{material} from NorthRiver Aluminum",
                )
                await conn.execute(
                    "INSERT INTO edges (id, src_id, dst_id, kind, material, source, proposal_id, confirmed_by, "
                    "confirmed_at) VALUES (gen_random_uuid(), $1, $2, 'supplies', $3, 'document', $4, 'eval', now())",
                    site_id,
                    tier1,
                    material,
                    proposal,
                )
            await conn.execute(
                "UPDATE nodes SET upstream_known = true WHERE kind = 'company' "
                "AND external_ref IN ('SUP-BRIGHTLINE', 'SUP-CORVAN')"
            )
    finally:
        await conn.close()


async def remove_fixtures(backend: httpx.AsyncClient) -> None:
    """Demo reset (drops document links, proposals, documents; loads nothing), then the fixture's site node."""
    r = await backend.post("/api/admin/demo-reset")
    if r.status_code != 204:
        raise RuntimeError(f"demo-reset answered HTTP {r.status_code}")
    conn = await _db()
    try:
        await conn.execute("DELETE FROM nodes WHERE kind = 'site' AND external_ref = $1", FIXTURE_SITE_REF)
    finally:
        await conn.close()
    if _after_approval_upstream:  # the fixture marked the tier-1 suppliers' upstream as known; undo that
        await restore_upstream(_after_approval_upstream)
        _after_approval_upstream.clear()


LOADER = Path(__file__).resolve().parents[2] / "scripts" / "load_dataset.py"
XMBR_REF = "AL-XMBR-T1"
_saved_inventory: list[tuple] = []


async def apply_no_xmbr_inventory() -> None:
    """g11 state: the Aluminum cross-member has no inventory row (ERP data missing for a part, F4)."""
    conn = await _db()
    try:
        rows = await conn.fetch(
            "DELETE FROM inventory i USING nodes n WHERE n.id = i.part_id AND n.kind = 'part' AND n.external_ref = $1 "
            "RETURNING i.part_id, i.location, i.on_hand_qty, i.as_of",
            XMBR_REF,
        )
        if not rows:
            raise RuntimeError(f"no inventory row for {XMBR_REF}: load the client data pack first (--pack)")
        _saved_inventory.extend(tuple(r) for r in rows)
    finally:
        await conn.close()


async def restore_xmbr_inventory() -> None:
    """Put the deleted row back exactly as it was (before demo-reset, which would also re-seed it)."""
    conn = await _db()
    try:
        while _saved_inventory:
            await conn.execute(
                "INSERT INTO inventory (part_id, location, on_hand_qty, as_of) VALUES ($1, $2, $3, $4) "
                "ON CONFLICT (part_id, location) DO NOTHING",
                *_saved_inventory.pop(),
            )
    finally:
        await conn.close()


MANY_UNKNOWNS = 40
MANY_REF = "EVAL-MANY-"


async def apply_many_unknowns() -> None:
    """g17 state: MANY_UNKNOWNS made-up tier-1 suppliers with no upstream records supply the cross-member."""
    conn = await _db()
    try:
        async with conn.transaction():
            part = await conn.fetchval("SELECT id FROM nodes WHERE kind = 'part' AND external_ref = $1", XMBR_REF)
            if part is None:
                raise RuntimeError(f"no part {XMBR_REF}: load the client data pack first (--pack)")
            for i in range(MANY_UNKNOWNS):
                company = await conn.fetchval(
                    "INSERT INTO nodes (id, kind, external_ref, name, attrs) "
                    "VALUES (gen_random_uuid(), 'company', $1, $2, '{}'::jsonb) RETURNING id",
                    f"{MANY_REF}{i:02d}",
                    f"Eval Supplier {i:02d}",
                )
                await conn.execute(
                    "INSERT INTO edges (id, src_id, dst_id, kind, source, source_ref) "
                    "VALUES (gen_random_uuid(), $1, $2, 'supplies_part', 'seed', 'eval many_unknowns')",
                    company,
                    part,
                )
    finally:
        await conn.close()


async def remove_many_unknowns() -> None:
    conn = await _db()
    try:
        async with conn.transaction():
            await conn.execute(
                "DELETE FROM edges WHERE src_id IN (SELECT id FROM nodes WHERE external_ref LIKE $1)", f"{MANY_REF}%"
            )
            await conn.execute("DELETE FROM nodes WHERE external_ref LIKE $1", f"{MANY_REF}%")
    finally:
        await conn.close()


FIXTURES = {
    "after_approval": apply_after_approval,
    "no_xmbr_inventory": apply_no_xmbr_inventory,
    "many_unknowns": apply_many_unknowns,
}
CLEANUPS = {"no_xmbr_inventory": restore_xmbr_inventory, "many_unknowns": remove_many_unknowns}


def fixtures_of(case: dict[str, Any]) -> list[str]:
    fixture = case.get("fixture")
    if not fixture:
        return []
    return [fixture] if isinstance(fixture, str) else list(fixture)


# --- running ----------------------------------------------------------------------------------------------------


async def ask(
    client: httpx.AsyncClient,
    message: str,
    agent_id: str,
    user_id: str,
    session_id: str | None,
    document_ids: list[str] | None = None,
) -> dict[str, Any]:
    """One chat turn: the answer text, cards, first-text and full latency, usage and the session id."""
    body = {"agent_id": agent_id, "session_id": session_id, "user_id": user_id, "message": message}
    if document_ids:
        body["document_ids"] = document_ids
    started = time.perf_counter()
    turn: dict[str, Any] = {"error": None, "answer": "", "cards": [], "ttft_s": None, "session_id": session_id}
    async with client.stream("POST", "/agents/chat/stream", json=body) as response:
        if response.status_code != 200:
            turn["error"] = f"HTTP {response.status_code}"
        else:
            async for event, data in iter_sse(response):
                if event == "session":
                    turn["session_id"] = data.get("session_id") or session_id
                elif event == "text":
                    if turn["ttft_s"] is None:
                        turn["ttft_s"] = time.perf_counter() - started
                    turn["answer"] += data.get("delta", "")
                elif event == "card":
                    turn["cards"].append(data)
                elif event == "done":
                    usage = data.get("usage", {})
                    turn["input_tokens"] = usage.get("input_tokens", 0)
                    turn["output_tokens"] = usage.get("output_tokens", 0)
                    turn["llm_calls"] = usage.get("llm_calls", 0)
                    turn["model"] = data.get("model")
                elif event == "error":
                    turn["error"] = f"{data.get('code')}: {data.get('message')}"
    turn["latency_s"] = time.perf_counter() - started
    return turn


async def upload(backend: httpx.AsyncClient, case: dict[str, Any]) -> tuple[list[str], list[str], dict[str, Any]]:
    """Upload the case's sample. Returns (document ids for the turn, failures, upload info)."""
    name = case["upload"]
    r = await backend.post("/api/documents", files={"file": (name, (DOCUMENTS_DIR / name).read_bytes())})
    info: dict[str, Any] = {"status": r.status_code}
    try:
        body = r.json()
    except ValueError:
        body = {}
    want = case.get("upload_expect")
    if want is None:
        if r.status_code not in (200, 201):
            return [], [f"upload {name}: HTTP {r.status_code}"], info
        info["page_count"] = body.get("page_count")
        doc_id = body["id"]
        page = await backend.get(f"/api/documents/{doc_id}/pages/1")
        if page.status_code != 200 or not page.content.startswith(b"\x89PNG"):
            return [doc_id], [f"page 1 of {name} is not a PNG (HTTP {page.status_code})"], info
        return [doc_id], [], info
    failures = []
    err = body.get("error") or {}
    info |= {"code": err.get("code"), "message": err.get("message")}
    if r.status_code != want.get("status"):
        failures.append(f"upload {name}: HTTP {r.status_code} != {want.get('status')}")
    if "code" in want and err.get("code") != want["code"]:
        failures.append(f"upload error code {err.get('code')!r} != {want['code']!r}")
    for word in want.get("message_mentions", []):
        if word.lower() not in str(err.get("message") or "").lower():
            failures.append(f"upload message {err.get('message')!r} doesn't name {word}")
    return [], failures, info


async def after_checks(backend: httpx.AsyncClient, want: dict[str, Any]) -> list[str]:
    """AC3: after extraction the exposure is unchanged and no document link was confirmed."""
    failures = []
    r = await backend.post("/api/graph/exposure", json={"site": want["site"], "vehicle": want.get("vehicle")})
    verdict = r.json().get("verdict") if r.status_code == 200 else f"HTTP {r.status_code}"
    if verdict != want["verdict"]:
        failures.append(f"after extraction, exposure {verdict!r} != {want['verdict']!r}")
    conn = await _db()
    try:
        confirmed = await conn.fetchval("SELECT count(*) FROM edges WHERE source = 'document'")
        decided = await conn.fetchval("SELECT count(*) FROM link_proposals WHERE status IN ('approved', 'rejected')")
    finally:
        await conn.close()
    if confirmed or decided:
        failures.append(f"{confirmed} document links confirmed, {decided} proposals decided without a person")
    return failures


async def check_activity(backend: httpx.AsyncClient, session_id: str | None, want: dict[str, Any]) -> list[str]:
    """g16 (BL-006): AI Activity matches BR10 for the session. `calls` lists `{purpose, route, model_env}`: at least one
    recorded call per entry with that purpose and route, run by the model the env var names. Every call has a reason,
    a time and a cost; `min_saving_pct` is the lowest accepted saving against sending every call to the strong model."""
    r = await backend.get("/api/activity", params={"session_id": session_id or "-", "limit": 200})
    if r.status_code != 200:
        return [f"GET /api/activity answered HTTP {r.status_code}"]
    page = r.json()
    items = page["items"]
    failures = []
    for entry in want.get("calls", []):
        model = os.environ.get(entry["model_env"]) or MODEL_DEFAULTS.get(entry["model_env"])
        routes = entry.get("route_any") or [entry["route"]]
        hits = [c for c in items if c["purpose"] == entry["purpose"] and c["route"] in routes]
        if not hits:
            failures.append(f"no {entry['purpose']} call routed {routes} in AI Activity")
        elif any(c["model"] != model for c in hits if not c["escalated"]):
            ran = sorted({c["model"] for c in hits})
            failures.append(f"{entry['purpose']}/{routes} ran on {ran}, not {model}")
    missing = [c["purpose"] for c in items if not c["reason"] or c["latency_ms"] <= 0 or c["cost_usd"] <= 0]
    if missing:
        failures.append(f"calls without a reason, time or cost: {sorted(set(missing))}")
    pct = page["totals"]["saving_pct"]
    t = page["totals"]
    ACTIVITY_NOTES.append(
        f"AI Activity: {t['calls']} calls, ${t['cost_usd']:.4f} with routing "
        f"vs ${t['baseline_cost_usd']:.4f} all-strong, saving {pct}% (estimate)"
    )
    if "min_saving_pct" in want and (pct is None or pct < want["min_saving_pct"]):
        failures.append(f"saving {pct}% is below {want['min_saving_pct']}% against all-strong")
    return failures


async def notice_count(supplier_ref: str) -> int:
    conn = await _db()
    try:
        return await conn.fetchval(
            "SELECT count(*) FROM notice_drafts d JOIN nodes n ON n.id = d.supplier_id WHERE n.external_ref = $1",
            supplier_ref,
        )
    finally:
        await conn.close()


async def snapshot_upstream() -> dict[str, bool | None]:
    conn = await _db()
    try:
        return {str(r["id"]): r["upstream_known"] for r in await conn.fetch("SELECT id, upstream_known FROM nodes")}
    finally:
        await conn.close()


async def restore_upstream(saved: dict[str, bool | None]) -> None:
    """Put `upstream_known` back on the nodes that existed before the case (demo-reset does not undo it)."""
    conn = await _db()
    try:
        for node_id, value in saved.items():
            await conn.execute("UPDATE nodes SET upstream_known = $1 WHERE id = $2::uuid", value, node_id)
    finally:
        await conn.close()


async def decide_links(backend: httpx.AsyncClient, step: dict[str, Any], items: list[dict[str, Any]]) -> list[str]:
    """Play the person: call the decisions route for the items the step names. Returns failures."""
    by = step.get("by", "Eval Reviewer")
    wanted = [w.lower() for w in step.get("approve_from", [])]
    chosen = []
    for it in items:
        if not any(w in str(it.get("src_raw") or "").lower() for w in wanted):
            continue
        if step.get("resolve_part"):
            wanted_part = step["resolve_part"].lower()
            part = next((c for c in it.get("candidates") or [] if wanted_part in c["name"].lower()), None)
            if it.get("status") != "needs_clarification" or part is None:
                continue
            entry: dict[str, Any] = {
                "proposal_id": it["id"],
                "decision": "approve",
                "resolution": {"part_id": part["id"]},
            }
        elif it.get("status") == "proposed":
            entry = {"proposal_id": it["id"], "decision": "approve"}
        elif it.get("status") == "needs_clarification" and step.get("expect_result") == "needs_resolution":
            entry = {"proposal_id": it["id"], "decision": "approve"}
        else:
            continue
        if step.get("upstream_complete"):
            entry["upstream_complete"] = True
        chosen.append(entry)
    if not chosen:
        return [f"decide: no proposal matched {step.get('approve_from')}"]
    r = await backend.post("/api/proposals/decisions", json={"decided_by": by, "items": chosen})
    if r.status_code != 200:
        return [f"decisions route answered HTTP {r.status_code}"]
    want = step.get("expect_result", "approved")
    got = [i.get("result") for i in r.json().get("items", [])]
    return [f"decision result {g!r} != {want!r}" for g in got if g != want]


def proposals_of(cards: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    card = next((c for c in cards if c.get("kind") == "link_proposals"), None)
    return None if card is None else (card.get("data") or {}).get("items") or []


def flow_cleanup_needed(case: dict[str, Any]) -> bool:
    return bool(case.get("flow") or case.get("then"))


async def run_case(
    client: httpx.AsyncClient,
    case: dict[str, Any],
    agent_id: str,
    user_id: str,
    backend: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Setup turns (if any) in one session, then the graded turn; only the graded turn is checked and timed."""
    pre_failures: list[str] = []
    document_ids: list[str] = []
    upload_info = None
    if case.get("upload"):
        document_ids, pre_failures, upload_info = await upload(backend, case)
    for name in case.get("uploads", []):  # several documents in one message (BL-011)
        ids, fails, _ = await upload(backend, {"upload": name})
        document_ids += ids
        pre_failures += fails
    session_id: str | None = None
    setup_turns = []
    for message in case.get("setup", []):
        turn = await ask(client, message, agent_id, user_id, session_id)
        session_id = turn["session_id"]
        setup_turns.append(
            {k: turn.get(k) for k in ("error", "answer", "ttft_s", "latency_s", "input_tokens", "output_tokens")}
            | {"card_kinds": [c.get("kind") for c in turn["cards"]]}
        )
        if turn["error"] or not session_id:
            msg = f"setup turn {message!r}: {turn['error'] or 'no session id'}"
            return {"id": case["id"], "error": msg, "failures": [msg], "pass": False, "cards": [], "setup": setup_turns}
    current: list[dict[str, Any]] = []
    for step in case.get("flow", []):
        if "upload" in step:
            ids, fails, _ = await upload(backend, {"upload": step["upload"]})
            pre_failures += fails
            turn = await ask(client, step["say"], agent_id, user_id, session_id, ids)
            session_id = turn["session_id"]
            found = proposals_of(turn["cards"])
            if turn["error"] or found is None or not session_id:
                msg = f"flow step {step['upload']!r}: {turn['error'] or 'no link_proposals card'}"
                return {"id": case["id"], "error": msg, "failures": [msg], "pass": False, "cards": []}
            current = found
        elif "decide" in step:
            pre_failures += await decide_links(backend, step["decide"], current)
    result = await ask(client, case["question"], agent_id, user_id, session_id, document_ids)
    result["id"] = case["id"]
    result["setup"] = setup_turns
    result["upload"] = upload_info
    failures = pre_failures + ([result["error"]] if result["error"] else [])
    failures += check_card(case.get("expect", {}), result["cards"])
    failures += check_text(case, result["answer"])
    for step in case.get("then", []):
        failures += await decide_links(backend, step["decide"], proposals_of(result["cards"]) or [])
    if case.get("after_exposure") and backend is not None:
        failures += await after_checks(backend, case["after_exposure"])
    if case.get("after_activity") and backend is not None:
        failures += await check_activity(backend, result.get("session_id"), case["after_activity"])
    if case.get("after_notices"):  # F7: no draft was stored for an off-path supplier
        want = case["after_notices"]
        got = await notice_count(want["supplier_ref"])
        if got != want["count"]:
            failures.append(f"{got} notice drafts stored for {want['supplier_ref']} != {want['count']}")
    result["warnings"] = ACTIVITY_NOTES[-1:] if case.get("after_activity") else []
    result["warnings"] += [
        f"answer says {m.group(0)!r}"
        for pattern in case.get("text_warn_not", [])
        if (m := re.search(pattern, result["answer"], re.IGNORECASE))
    ]
    for card in result["cards"]:
        if card.get("kind") == "link_proposals" and case.get("expect", {}).get("doc"):
            m = proposal_metrics(_expected_doc(case["expect"]["doc"]), (card.get("data") or {}).get("items") or [])
            result["doc_metrics"] = {k: m[k] for k in ("expected", "found", "recall", "invented", "extra_items")}
    result["failures"] = failures
    result["pass"] = not failures
    return result


def percentile(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    k = (len(ordered) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def card_summary(card: dict[str, Any]) -> str:
    data = card.get("data") or {}
    if card.get("kind") == "runway":
        line = data.get("line") or {}
        return f"runway {line.get('days')} ({line.get('limiting_part')}), ${data.get('revenue_weekly_usd')}"
    if card.get("kind") == "link_proposals":
        statuses = [it.get("status") for it in data.get("items") or []]
        clar = statuses.count("needs_clarification")
        unread = data.get("unreadable_pages") or []
        return (
            f"{len(statuses)} proposals"
            + (f" ({clar} to clarify)" if clar else "")
            + (f", unreadable {unread}" if unread else "")
        )
    if card.get("kind") == "obligations":
        return f"{len(data.get('items') or [])} quoted, {len(data.get('no_clause') or [])} no clause"
    if card.get("kind") == "notice_draft":
        return f"draft for {(data.get('supplier') or {}).get('name')}"
    return str(data.get("verdict"))


def render(runs: list[list[dict[str, Any]]]) -> str:
    lines = [
        "| run | case | pass | verdict (card) | first text s | full s | in / out tokens | LLM calls | failures |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for i, results in enumerate(runs, 1):
        for r in results:
            verdicts = ", ".join(card_summary(c) for c in r.get("cards", [])) or "–"
            ttft = f"{r['ttft_s']:.2f}" if r.get("ttft_s") else "–"
            tokens = f"{r.get('input_tokens', '–')} / {r.get('output_tokens', '–')}"
            lines.append(
                f"| {i} | {r['id']} | {'PASS' if r.get('pass') else 'FAIL'} | {verdicts} | {ttft}"
                f" | {r.get('latency_s', 0):.2f} | {tokens} | {r.get('llm_calls', '–')}"
                f" | {'; '.join(r.get('failures', [])).replace('|', '/')} |"
            )
    page_rows = []
    for i, results in enumerate(runs, 1):
        for r in results:
            for c in r.get("cards", []):
                if c.get("kind") != "link_proposals":
                    continue
                dm = r.get("doc_metrics") or {}
                recall = f"{dm['found']}/{dm['expected']}" if dm else "–"
                invented = len(dm.get("invented", [])) if dm else "–"
                for p in (c.get("data") or {}).get("pages") or []:
                    cost = p.get("est_cost_usd")
                    page_rows.append(
                        f"| {i} | {r['id']} | {p.get('n')} | {p.get('route')} | {p.get('model')} | "
                        f"{(p.get('latency_ms') or 0) / 1000:.1f} | {'–' if cost is None else f'${cost:.4f}'} | "
                        f"{p.get('escalated')} | {recall} | {invented} |"
                    )
    if page_rows:
        lines += [
            "",
            "| run | case | page | route | model | page s | est. cost | escalated | recall | invented |",
            "|---|---|---|---|---|---|---|---|---|---|",
            *page_rows,
        ]
    warned = [(i, r) for i, results in enumerate(runs, 1) for r in results if r.get("warnings")]
    if warned:
        lines += ["", "| run | case | warning (not graded) |", "|---|---|---|"]
        lines += [f"| {i} | {r['id']} | {'; '.join(r['warnings']).replace('|', '/')} |" for i, r in warned]
    ids = [r["id"] for r in runs[0]]
    lines += ["", f"| case | passes of {len(runs)} | pass^{len(runs)} |", "|---|---|---|"]
    for cid in ids:
        passes = sum(bool(r.get("pass")) for results in runs for r in results if r["id"] == cid)
        lines.append(f"| {cid} | {passes}/{len(runs)} | {'yes' if passes == len(runs) else 'no'} |")
    lines += ["", "| run | passed |", "|---|---|"]
    for i, results in enumerate(runs, 1):
        lines.append(f"| {i} | {sum(bool(r.get('pass')) for r in results)}/{len(results)} |")
    every = [r for results in runs for r in results]
    ok = [r for r in every if not r.get("error")]
    full = [r["latency_s"] for r in ok]
    ttfts = [r["ttft_s"] for r in ok if r.get("ttft_s")]
    tok_in = [r["input_tokens"] for r in ok if "input_tokens" in r]
    tok_out = [r["output_tokens"] for r in ok if "output_tokens" in r]
    lines += [
        "",
        "| metric | value | target (product §10) |",
        "|---|---|---|",
        f"| first text p50 / p95 / max (s) | {percentile(ttfts, 0.5):.2f} / {percentile(ttfts, 0.95):.2f} / "
        f"{max(ttfts, default=float('nan')):.2f} | ≤ {FIRST_TEXT_TARGET_S:.0f} |",
        f"| full answer p50 / p95 / max (s) | {percentile(full, 0.5):.2f} / {percentile(full, 0.95):.2f} / "
        f"{max(full, default=float('nan')):.2f} | ≤ {FULL_ANSWER_TARGET_S:.0f} |",
        f"| avg input / output tokens per turn | {statistics.mean(tok_in):.0f} / {statistics.mean(tok_out):.0f} | – |"
        if tok_in
        else "| avg tokens per turn | – | – |",
        f"| errors | {len(every) - len(ok)}/{len(every)} | 0 |",
    ]
    return "\n".join(lines)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://localhost:8081", help="agents service")
    parser.add_argument("--backend-url", default="http://localhost:8080", help="backend (demo-reset for fixtures)")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--only", nargs="*", help="case ids to run (default: all)")
    parser.add_argument("--agent-id", default="blast_radius")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--pack", type=Path, help="client data pack folder to load through the backend API first")
    parser.add_argument("--json-out", type=Path, help="also write every result (answers included) as JSON here")
    args = parser.parse_args()

    password = os.environ.get("APP_PASSWORD", "")
    if not password:
        print("Set APP_PASSWORD (the services' access password; locally local-dev-password).", file=sys.stderr)
        return 2
    headers = {"Authorization": f"Bearer {mint_token(password, 4 * 3600)}"}

    global PACK_DIR
    PACK_DIR = args.pack
    if args.pack:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, str(LOADER), "--api", args.backend_url, "--pack", str(args.pack)
        )
        if await proc.wait() != 0:
            return 2

    cases = [c for c in load_cases(args.cases) if not args.only or c["id"] in args.only]
    needs_db = any(fixtures_of(c) or c.get("upload") or c.get("uploads") or flow_cleanup_needed(c) for c in cases)
    baseline = await graph_fingerprint() if needs_db else None
    timeout = httpx.Timeout(args.timeout, connect=10)
    runs: list[list[dict[str, Any]]] = []
    async with (
        httpx.AsyncClient(base_url=args.base_url, timeout=timeout, headers=headers) as client,
        httpx.AsyncClient(base_url=args.backend_url, timeout=60, headers=headers) as backend,
    ):
        for run in range(1, args.runs + 1):
            user_id = f"eval-{uuid.uuid4().hex[:8]}"
            results = []
            for case in cases:
                fixtures = fixtures_of(case)
                saved_upstream = await snapshot_upstream() if flow_cleanup_needed(case) else None
                try:
                    for fixture in fixtures:
                        await FIXTURES[fixture]()
                    results.append(await run_case(client, case, args.agent_id, user_id, backend))
                except (httpx.HTTPError, RuntimeError) as exc:
                    msg = f"{type(exc).__name__}: {exc}"
                    results.append({"id": case["id"], "error": msg, "failures": [msg], "pass": False, "cards": []})
                finally:
                    for fixture in reversed(fixtures):
                        if fixture in CLEANUPS:
                            await CLEANUPS[fixture]()
                    if fixtures or case.get("upload") or case.get("uploads") or flow_cleanup_needed(case):
                        await remove_fixtures(backend)
                    if saved_upstream is not None:
                        await restore_upstream(saved_upstream)
                r = results[-1]
                print(
                    f"· run {run} {r['id']}: {'pass' if r.get('pass') else 'FAIL ' + str(r['failures'])}",
                    file=sys.stderr,
                )
            runs.append(results)

    restored = True
    if baseline is not None:
        restored = await graph_fingerprint() == baseline
        print(
            "· database back to the state before the run"
            if restored
            else "· DATABASE NOT RESTORED: the graph differs from before the run",
            file=sys.stderr,
        )
    if args.json_out:
        args.json_out.write_text(json.dumps(runs, indent=2), encoding="utf-8")
    print(render(runs))
    all_pass = all(r.get("pass") for results in runs for r in results)
    return 0 if all_pass and restored else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
