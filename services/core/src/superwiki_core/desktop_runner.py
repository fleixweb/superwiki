from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import time
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config

from superwiki_core.application.importing import (
    process_next_import_task,
    purge_expired_import_sources,
)
from superwiki_core.config import settings
from superwiki_core.infrastructure.db.session import async_session_factory
from superwiki_core.infrastructure.providers.selector import release_idle_local_embedding
from superwiki_core.infrastructure.storage import LocalFileStorage
from superwiki_core.seed.loader import seed_default_fields

logger = logging.getLogger("superwiki.desktop")


def run_alembic_upgrade() -> None:
    core_root = Path(__file__).resolve().parents[2]
    ini_path = core_root / "alembic.ini"
    if not ini_path.is_file():
        logger.warning("alembic.ini not found at %s; skipping auto-migration.", ini_path)
        return
    cfg = Config(str(ini_path))
    cfg.set_main_option("script_location", str(core_root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(cfg, "head")


async def _bootstrap_seed() -> None:
    async with async_session_factory() as session:
        inserted = await seed_default_fields(session)
        await session.commit()
        if inserted:
            logger.info("Seeded %d default foreign-trade field definitions.", inserted)


async def _local_worker_loop(stop_event: asyncio.Event, poll_interval: float = 1.5) -> None:
    storage = LocalFileStorage()
    last_purge_monotonic = 0.0
    while not stop_event.is_set():
        try:
            async with async_session_factory() as session:
                task = await process_next_import_task(
                    session,
                    worker_id="desktop-local-worker",
                    storage=storage,
                )
                now_mono = time.monotonic()
                if now_mono - last_purge_monotonic >= 3600.0:
                    purged = await purge_expired_import_sources(session, storage=storage)
                    last_purge_monotonic = now_mono
                    if purged:
                        logger.info("Purged %d expired import source files.", purged)
                await session.commit()
            if task is not None:
                continue
        except Exception:
            logger.exception("Desktop local worker tick failed.")
        release_idle_local_embedding()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop_event.wait(), timeout=poll_interval)


async def run_desktop_core(host: str, port: int, skip_migrate: bool = False) -> None:
    if not skip_migrate:
        await _bootstrap_seed()

    stop_event = asyncio.Event()
    worker_task = asyncio.create_task(_local_worker_loop(stop_event))
    try:
        config = uvicorn.Config(
            "superwiki_core.main:app",
            host=host,
            port=port,
            log_level="info",
        )
        server = uvicorn.Server(config)
        await server.serve()
    finally:
        stop_event.set()
        await worker_task


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SuperWiki desktop local API + worker.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--skip-migrate", action="store_true")
    args = parser.parse_args()
    if not args.skip_migrate:
        run_alembic_upgrade()
    asyncio.run(run_desktop_core(host=args.host, port=args.port, skip_migrate=args.skip_migrate))


if __name__ == "__main__":
    main()
