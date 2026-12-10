from __future__ import annotations

import asyncio
import logging
import sys

from bot.app import TournamentBot
from core.config import get_settings
from core.dependencies import ServiceContainer
from core.logger import setup_logging


async def run_bot() -> None:
    settings = get_settings()
    logger = setup_logging(level=settings.log_level)

    if not settings.bot_token:
        logger.error("BOT_TOKEN is not configured in .env. Aborting startup.")
        sys.exit(1)

    services = ServiceContainer.build(settings)

    try:
        db_ok = await services.db.ping()
        if not db_ok:
            logger.error("MySQL ping failed.")
            sys.exit(1)
        logger.info("Database connection verified successfully.")
    except Exception as exc:
        logger.exception("Failed to connect to database on startup: %s", exc)
        await services.close()
        sys.exit(1)

    bot = TournamentBot(services)
    bot.load_all_cogs()

    try:
        await bot.start(settings.bot_token)
    finally:
        if not bot.is_closed():
            await bot.close()


def main() -> None:
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logging.getLogger("tournament_bot").info("Shutdown requested via KeyboardInterrupt.")


if __name__ == "__main__":
    main()
