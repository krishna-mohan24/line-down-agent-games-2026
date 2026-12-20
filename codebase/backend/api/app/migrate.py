"""Entry point of the `ag-db-migrate` Cloud Run job (and the local `migrate` compose service).

    python -m app.migrate            # alembic upgrade head, then the idempotent article seed
    python -m app.migrate --no-seed  # schema only

Runs inside Google Cloud next to the database (private IP), never from a laptop or a CI runner.
Embeddings are not created here: the reindex job does that (CI starts it after this job).
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path

from ag_common.logs import setup_logging
from alembic import command
from alembic.config import Config

from app.seed.run import seed

log = logging.getLogger("app.migrate")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-seed", action="store_true")
    args = parser.parse_args()
    setup_logging()

    config = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    log.info("running migrations")
    command.upgrade(config, "head")
    if not args.no_seed:
        created, updated = asyncio.run(seed())
        log.info("seed complete", extra={"articles_created": created, "articles_updated": updated})


if __name__ == "__main__":
    main()
