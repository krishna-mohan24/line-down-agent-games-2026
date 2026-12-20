#!/usr/bin/env python3
"""Get the deployed app ready for the 1:30 demo (BL-008). Standard library only, so it runs on any OS.

    python scripts/demo_prep.py warm  --backend https://<backend-url> --agents https://<agents-url>
    python scripts/demo_prep.py reset --backend https://<backend-url> --site "<site the demo asks about>"
    python scripts/demo_prep.py check --backend https://<backend-url> --site "<site the demo asks about>"

  warm   Wake both Cloud Run services (min 0 instances, ADR 016) and print how long each took. Run it a few
         minutes before presenting, then again right before.
  reset  Put the app back to the demo's starting state (POST /api/admin/demo-reset: drops document links,
         proposals, notice drafts, AI activity and documents), then run `check`. It loads no data: the client
         pack must already be loaded (scripts/load_dataset.py).
  check  Ask the exposure route about the demo site and require "cannot_rule_out" with no confirmed path and
         at least one supplier listed as having no upstream records (moment 1).
         Exit code 0 means ready to present; anything else means do not start the demo.

The site name is passed in, never stored here (ADR 018). The access password is read from the environment
variable named by --password-env (default APP_PASSWORD), never from an argument.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

READY = "cannot_rule_out"
WARM_TRIES = 12
WARM_PAUSE_S = 5.0


def call(method: str, url: str, body: dict | None = None, cookie: str | None = None, timeout: float = 60.0):
    """Return (status, parsed JSON or None, Set-Cookie value or None). HTTP errors return their status."""
    headers = {"Content-Type": "application/json"} if body is not None else {}
    if cookie:
        headers["Cookie"] = cookie
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (operator-supplied URL)
            raw = response.read()
            set_cookie = response.headers.get("Set-Cookie")
            return response.status, (json.loads(raw) if raw else None), (set_cookie.split(";")[0] if set_cookie else None)
    except urllib.error.HTTPError as exc:
        text = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(text), None
        except ValueError:
            return exc.code, text[:300], None


def login(backend: str, password_env: str) -> str:
    password = os.environ.get(password_env, "")
    if not password:
        sys.exit(f"Set the access password in the environment variable {password_env}.")
    status, _, cookie = call("POST", backend.rstrip("/") + "/api/auth/login", {"password": password})
    if status not in (200, 204) or not cookie:
        sys.exit(f"Login failed (HTTP {status}). Check the password and the backend URL.")
    return cookie


def warm_one(name: str, url: str) -> bool:
    """Poll one health URL until it answers 200. Returns False if it never does."""
    start = time.monotonic()
    for attempt in range(1, WARM_TRIES + 1):
        try:
            status, _, _ = call("GET", url, timeout=30.0)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            status = f"error {type(exc).__name__}"
        elapsed = time.monotonic() - start
        if status == 200:
            print(f"  {name}: ready after {elapsed:.1f} s ({attempt} tries)")
            return True
        print(f"  {name}: not ready ({status}), {elapsed:.1f} s so far")
        time.sleep(WARM_PAUSE_S)
    print(f"  {name}: STILL NOT READY. Do not present live; switch to the recording.")
    return False


def cmd_warm(args: argparse.Namespace) -> int:
    print("Warming both services")
    ok_backend = warm_one("backend", args.backend.rstrip("/") + "/api/health")
    ok_agents = warm_one("agents ", args.agents.rstrip("/") + "/agents/health")
    return 0 if ok_backend and ok_agents else 1


def cmd_check(args: argparse.Namespace, cookie: str | None = None) -> int:
    cookie = cookie or login(args.backend, args.password_env)
    status, body, _ = call("POST", args.backend.rstrip("/") + "/api/graph/exposure", {"site": args.site}, cookie)
    if status != 200 or not isinstance(body, dict):
        print(f"check: exposure route answered HTTP {status}: {body}")
        return 1
    verdict = body.get("verdict")
    if verdict != READY:
        print(f"check: NOT READY. The demo site gives '{verdict}', expected '{READY}'.")
        print("  If it says 'exposed', a document link is still in the map: run `reset`.")
        print("  If it says 'not_exposed' or the site is unknown, the client pack is not loaded: run load_dataset.py.")
        return 1
    if body.get("paths") or not body.get("unknowns"):
        print("check: NOT READY. Moment 1 needs no confirmed path and at least one supplier with no upstream records.")
        print(f"  Found {len(body.get('paths', []))} path(s) and {len(body.get('unknowns', []))} unknown(s).")
        return 1
    names = ", ".join(u.get("name", "?") for u in body["unknowns"])
    print(f"check: ready. Verdict '{READY}', no confirmed path; no upstream records for: {names}.")
    return 0


def cmd_reset(args: argparse.Namespace) -> int:
    cookie = login(args.backend, args.password_env)
    status, body, _ = call("POST", args.backend.rstrip("/") + "/api/admin/demo-reset", None, cookie)
    if status != 204:
        print(f"reset: failed, HTTP {status}: {body}")
        return 1
    print("reset: done.")
    return cmd_check(args, cookie)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["warm", "reset", "check"])
    parser.add_argument("--backend", required=True, help="backend base URL")
    parser.add_argument("--agents", help="agents service base URL (warm only)")
    parser.add_argument("--site", help="site the demo asks about (reset and check)")
    parser.add_argument("--password-env", default="APP_PASSWORD", help="env var holding the access password")
    args = parser.parse_args()
    if args.command == "warm" and not args.agents:
        parser.error("warm needs --agents")
    if args.command in ("reset", "check") and not args.site:
        parser.error(f"{args.command} needs --site")
    sys.exit({"warm": cmd_warm, "reset": cmd_reset, "check": cmd_check}[args.command](args))


if __name__ == "__main__":
    main()
