from __future__ import annotations

import logging

import disnake
from disnake.ext import commands

from core.dependencies import ServiceContainer
from bot.checks.permissions import InteractionGuard
from bot.components.state import EphemeralStateStore
from tasks.scheduler import BackgroundTaskRunner

logger = logging.getLogger(__name__)

COGS = (
    "bot.cogs.administration",
    "bot.cogs.tournament",
)


class TournamentBot(commands.InteractionBot):


    def __init__(self, services: ServiceContainer) -> None:
        intents = disnake.Intents.default()
        intents.guilds = True
        intents.members = True
        super().__init__(
            intents=intents,
            command_sync_flags=commands.CommandSyncFlags.default(),
        )
        self.services = services
        self.state = EphemeralStateStore()
        self.guard = InteractionGuard()
        self.tasks_runner = BackgroundTaskRunner(self)
        self._workers_started = False

    def load_all_cogs(self) -> None:
        for ext in COGS:
            self.load_extension(ext)
            logger.info("Loaded cog extension: %s", ext)

    async def on_ready(self) -> None:
        logger.info(
            "Connected to Discord as %s (ID: %s)", self.user, self.user.id if self.user else "?"
        )
        if not self._workers_started:
            self.tasks_runner.start()
            self._workers_started = True

    async def close(self) -> None:
        await self.tasks_runner.stop()
        await self.services.close()
        await super().close()
