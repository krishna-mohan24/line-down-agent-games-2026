#!/usr/bin/env python3
"""Load a client data pack through the API (ADR 018). Nothing in this repo holds client data: the pack is a folder of
JSON files kept outside the repo (and, in the cloud, in the private client-data bucket).

    python scripts/load_dataset.py --api http://localhost:8080 --pack ../client-data/<client>/<version>
    python scripts/load_dataset.py --api https://<service-url> --pack <dir> --password-env APP_PASSWORD

The pack folder holds graph.json ({"nodes": [...], "edges": [...]}), erp.json ({"production_plans", "inventory",
"shipments"}) and, optionally, terms.json ({"contract", "clauses", "supplier_refs"}: the standard purchase terms). A shipment may give "eta" (a date) or "eta_production_days" (weekdays from today, resolved here).
The access password is read from the environment variable named by --password-env, never from an argument.
Standard library only, so it runs on any OS.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path


def add_production_days(start: date, days: int) -> date:
    """`start` plus `days` weekdays (5 production days a week, product BR5)."""
    current, remaining = start, days
    while remaining > 0:
        current += timedelta(days=1)
        if current.weekday() < 5:
            remaining -= 1
    return current


def read_part(pack: Path, name: str, keys: tuple[str, ...]) -> dict:
    path = pack / name
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: data[k] for k in keys if k in data}  # drops "_note" and any other metadata


def resolve_etas(erp: dict, today: date) -> dict:
    for s in erp.get("shipments", []):
        days = s.pop("eta_production_days", None)
        if days is not None and "eta" not in s:
            s["eta"] = add_production_days(today, int(days)).isoformat()
    return erp


def post(api: str, path: str, body: dict, cookie: str | None) -> tuple[dict, str | None]:
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    request = urllib.request.Request(api.rstrip("/") + path, json.dumps(body).encode(), headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 (operator-supplied URL)
            set_cookie = response.headers.get("Set-Cookie")
            return json.loads(response.read() or b"{}"), (set_cookie.split(";")[0] if set_cookie else None)
    except urllib.error.HTTPError as exc:
        sys.exit(f"{path}: HTTP {exc.code}: {exc.read().decode(errors='replace')[:500]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, help="Backend base URL, e.g. http://localhost:8080")
    parser.add_argument("--pack", required=True, type=Path, help="Folder with graph.json, erp.json and terms.json")
    parser.add_argument("--password-env", default="APP_PASSWORD", help="Env var holding the access password")
    args = parser.parse_args()

    graph = read_part(args.pack, "graph.json", ("nodes", "edges"))
    erp = resolve_etas(read_part(args.pack, "erp.json", ("production_plans", "inventory", "shipments")), date.today())
    terms = read_part(args.pack, "terms.json", ("contract", "clauses", "supplier_refs"))
    if not graph and not erp and not terms:
        sys.exit(f"no graph.json, erp.json or terms.json in {args.pack}")

    password = os.environ.get(args.password_env, "")
    cookie = post(args.api, "/api/auth/login", {"password": password}, None)[1] if password else None
    if graph:
        print("graph:", post(args.api, "/api/ingest/graph", graph, cookie)[0]["counts"])
    if erp:
        print("erp:", post(args.api, "/api/ingest/erp", erp, cookie)[0]["counts"])
    if terms:  # after the graph: the suppliers it names must exist
        print("terms:", post(args.api, "/api/ingest/terms", terms, cookie)[0]["counts"])


if __name__ == "__main__":
    main()
