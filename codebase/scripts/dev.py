#!/usr/bin/env python3
"""Local development helper. Works on Windows, macOS and Linux; needs only Python 3.9+ and Docker.

    python3 scripts/dev.py doctor          check Docker, gcloud credentials, project, ports
    python3 scripts/dev.py up [-d]         start the whole stack (creates .env from .env.example the first time)
    python3 scripts/dev.py down [--volumes]
    python3 scripts/dev.py logs [service]
    python3 scripts/dev.py ps
    python3 scripts/dev.py reindex         run the reindex job container once
    python3 scripts/dev.py test <project>  run a Python project's lint and tests in a container
                                           (backend, agents, common, reindex, embed)
    python3 scripts/dev.py lock            update every uv.lock and frontend/package-lock.json after a dependency change

Windows: use `py` instead of `python3`. Run from anywhere; paths are resolved from this file.
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import socket
import subprocess
import sys
from pathlib import Path

CODEBASE = Path(__file__).resolve().parent.parent
ENV_FILE = CODEBASE / ".env"
UV_IMAGE = "ghcr.io/astral-sh/uv:python3.13-bookworm-slim"
NODE_IMAGE = "node:22-alpine"

PY_PROJECTS = {
    "common": "packages/common",
    "backend": "backend/api",
    "agents": "agents",
    "reindex": "jobs/scheduled/reindex-knowledge",
    "embed": "jobs/events/embed-article",
}


def say(msg: str) -> None:
    print(f"[dev] {msg}", flush=True)


def fail(msg: str) -> None:
    print(f"[dev] ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip().strip("\"'")
    return values


def gcloud_config_dir(env: dict[str, str]) -> Path:
    configured = env.get("GCLOUD_CONFIG_DIR") or os.environ.get("CLOUDSDK_CONFIG")
    if configured:
        return Path(configured).expanduser()
    if platform.system() == "Windows":
        return Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "gcloud"
    return Path.home() / ".config" / "gcloud"


def compose_env() -> dict[str, str]:
    """Environment for `docker compose`: resolves the per-OS gcloud folder and the Linux user id."""
    env = dict(os.environ)
    env["GCLOUD_CONFIG_DIR"] = str(gcloud_config_dir(read_env()))
    if platform.system() == "Linux" and hasattr(os, "getuid"):
        env["HOST_UID"] = str(os.getuid())
    return env


def run(cmd: list[str], env: dict[str, str] | None = None, check: bool = True) -> int:
    say("$ " + " ".join(cmd))
    code = subprocess.call(cmd, cwd=str(CODEBASE), env=env)
    if check and code != 0:
        fail(f"command failed with exit code {code}")
    return code


def compose(*args: str) -> int:
    return run(["docker", "compose", *args], env=compose_env(), check=False)


def ensure_env_file() -> None:
    if not ENV_FILE.exists():
        shutil.copyfile(CODEBASE / ".env.example", ENV_FILE)
        say(f"created {ENV_FILE} from .env.example")
    if not read_env().get("GOOGLE_CLOUD_PROJECT"):
        fail(f"set GOOGLE_CLOUD_PROJECT in {ENV_FILE} (your team's Google Cloud project id), then run this again")


def user_args() -> list[str]:
    """On Linux, run throwaway containers as you, so files they write into the repo are yours, not root's."""
    if platform.system() == "Linux" and hasattr(os, "getuid"):
        return ["--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp"]
    return []


def lock() -> None:
    """Update the lockfiles (keeps pinned versions unless pyproject.toml/package.json changed). Uses Docker."""
    for name, rel in PY_PROJECTS.items():
        say(f"locking {name}")
        run(["docker", "run", "--rm", *user_args(), "-v", f"{CODEBASE}:/work", "-w", f"/work/{rel}",
             UV_IMAGE, "uv", "lock"])
    say("locking frontend")
    run(["docker", "run", "--rm", *user_args(), "-v", f"{CODEBASE / 'frontend'}:/app", "-w", "/app", NODE_IMAGE,
         "npm", "install", "--package-lock-only", "--no-audit", "--no-fund"])


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def our_ports() -> str:
    """Published ports of this stack's running containers (so a port held by our own Postgres is not a problem)."""
    try:
        return subprocess.run(
            ["docker", "ps", "--filter", "label=com.docker.compose.project=agent-games", "--format", "{{.Ports}}"],
            capture_output=True, text=True, timeout=20,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def doctor() -> None:
    ok = True

    def check(cond: bool, good: str, bad: str) -> None:
        nonlocal ok
        print(("  ok   " if cond else "  FIX  ") + (good if cond else bad))
        ok = ok and cond

    print("Checking your local setup:")
    docker = shutil.which("docker") is not None
    check(docker, "docker is installed", "install Docker Desktop, OrbStack, Podman Desktop or Rancher Desktop")
    if docker:
        running = subprocess.call(["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
        check(running, "docker is running", "start Docker")
        has_compose = subprocess.call(["docker", "compose", "version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
        check(has_compose, "docker compose v2 is available", "update Docker to get `docker compose`")
    env = read_env()
    check(ENV_FILE.exists(), f"{ENV_FILE.name} exists", "run `dev.py up` once, or copy .env.example to .env")
    check(bool(env.get("GOOGLE_CLOUD_PROJECT")), "GOOGLE_CLOUD_PROJECT is set", "set GOOGLE_CLOUD_PROJECT in codebase/.env")
    adc = gcloud_config_dir(env) / "application_default_credentials.json"
    check(adc.exists(), f"gcloud credentials found ({adc})", "run: gcloud auth application-default login")
    check(shutil.which("gcloud") is not None, "gcloud CLI is installed", "install the Google Cloud CLI (needed to log in)")
    ours = our_ports() if docker else ""
    for port in (5173, 8080, 8081, 8082, 5432):
        check(port_free(port) or f":{port}->" in ours or not docker, f"port {port} is free (or already ours)", f"port {port} is in use: stop what uses it")
    print("\nAll good. Next: python3 scripts/dev.py up" if ok else "\nFix the items marked FIX, then run doctor again.")
    print("Vertex AI access itself is checked when the stack starts: a 403 in the backend or agents logs means your\n"
          "account or project lacks Vertex AI permission (ask the organizers).")
    sys.exit(0 if ok else 1)


def test(project: str) -> None:
    rel = PY_PROJECTS[project]
    # Run in the uv image on the compose network so backend API tests can reach the `postgres` service.
    compose("up", "-d", "--wait", "postgres")
    password = read_env().get("APP_DB_PASSWORD", "changeme-local")
    db_url = f"postgresql+asyncpg://app:{password}@postgres:5432/app_test"
    run(["docker", "run", "--rm", *user_args(), "--network", "agent-games_default",
         "-v", f"{CODEBASE}:/work", "-w", f"/work/{rel}",
         "-e", "UV_PROJECT_ENVIRONMENT=/tmp/venv", "-e", f"TEST_DATABASE_URL={db_url}",
         UV_IMAGE, "sh", "-c", "uv sync --frozen && uv run ruff check . && uv run pytest -q"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    up = sub.add_parser("up")
    up.add_argument("-d", "--detach", action="store_true")
    down = sub.add_parser("down")
    down.add_argument("--volumes", action="store_true", help="also delete the local database")
    logs = sub.add_parser("logs")
    logs.add_argument("service", nargs="?")
    sub.add_parser("ps")
    sub.add_parser("reindex")
    t = sub.add_parser("test")
    t.add_argument("project", choices=list(PY_PROJECTS))
    sub.add_parser("lock")
    args = parser.parse_args()

    if args.cmd == "doctor":
        doctor()
    elif args.cmd == "up":
        ensure_env_file()
        adc = gcloud_config_dir(read_env()) / "application_default_credentials.json"
        if not adc.exists():
            fail(f"no gcloud credentials at {adc}. Run: gcloud auth application-default login")
        sys.exit(compose("up", "--build", *(["-d"] if args.detach else [])))
    elif args.cmd == "down":
        sys.exit(compose("down", *(["--volumes"] if args.volumes else [])))
    elif args.cmd == "logs":
        sys.exit(compose("logs", "-f", *([args.service] if args.service else [])))
    elif args.cmd == "ps":
        sys.exit(compose("ps"))
    elif args.cmd == "reindex":
        sys.exit(compose("run", "--rm", "reindex"))
    elif args.cmd == "test":
        test(args.project)
    elif args.cmd == "lock":
        lock()


if __name__ == "__main__":
    main()
