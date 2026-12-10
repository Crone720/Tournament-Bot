from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING

import disnake

from bot.components.builders import build_notice_container

if TYPE_CHECKING:
    from bot.app import TournamentBot
    from bot.cogs.administration import AdministrationCog

logger = logging.getLogger(__name__)


class BackgroundTaskRunner:


    def __init__(self, bot: TournamentBot) -> None:
        self._bot = bot
        self._scheduler_task: asyncio.Task[None] | None = None
        self._sheets_task: asyncio.Task[None] | None = None
        self._stopped = asyncio.Event()

    def start(self) -> None:
        if self._scheduler_task is None or self._scheduler_task.done():
            self._scheduler_task = asyncio.create_task(
                self._scheduler_loop(), name="tournament_scheduler"
            )
        if self._sheets_task is None or self._sheets_task.done():
            self._sheets_task = asyncio.create_task(
                self._sheets_sync_loop(), name="google_sheets_sync"
            )
        logger.info("Background scheduler and Google Sheets sync workers started.")

    async def stop(self) -> None:
        self._stopped.set()
        for task in (self._scheduler_task, self._sheets_task):
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        logger.info("Background workers stopped cleanly.")

    async def _on_registration_closed(self, tournament_id: int) -> None:
        admin_cog: AdministrationCog | None = self._bot.get_cog("AdministrationCog")
        if admin_cog is not None:
            await admin_cog.refresh_public_message(tournament_id)
        await self._notify_guild_log(
            tournament_id,
            "Приём заявок завершён",
            "Регистрация на турнир автоматически закрыта по расписанию.",
        )

    async def _on_tournament_started(self, tournament_id: int) -> None:
        admin_cog: AdministrationCog | None = self._bot.get_cog("AdministrationCog")
        if admin_cog is not None:
            await admin_cog.refresh_public_message(tournament_id)
        await self._notify_guild_log(
            tournament_id,
            "Наступило время начала турнира",
            "Турнир переведён в статус «Готов к началу». Сформируйте сетку в меню администратора.",
        )

    async def _notify_guild_log(self, tournament_id: int, title: str, text: str) -> None:
        try:
            t = await self._bot.services.tournaments.get_tournament(tournament_id)
            gs = await self._bot.services.guilds.get_settings(t.guild_id)
            if not gs.notifications_enabled or not gs.log_channel_id:
                return
            ch = self._bot.get_channel(gs.log_channel_id) or await self._bot.fetch_channel(
                gs.log_channel_id
            )
            if isinstance(ch, (disnake.TextChannel, disnake.Thread)):
                await ch.send(
                    components=build_notice_container(
                        f"{title} — {t.name}", text, color=t.embed_color
                    )
                )
        except Exception as exc:
            logger.debug("Could not post log channel notification for #%s: %s", tournament_id, exc)

    async def _scheduler_loop(self) -> None:
        interval = max(5, self._bot.services.settings.scheduler_poll_interval)
        await self._bot.wait_until_ready()
        while not self._stopped.is_set():
            try:
                await self._bot.services.scheduler.process_due_tasks(
                    on_registration_closed=self._on_registration_closed,
                    on_tournament_started=self._on_tournament_started,
                )
            except Exception:
                logger.exception("Error in background scheduler loop")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stopped.wait(), timeout=interval)

    async def _sheets_sync_loop(self) -> None:
        interval = max(5, self._bot.services.settings.sheets_sync_interval)
        await self._bot.wait_until_ready()
        while not self._stopped.is_set():
            try:
                await self._bot.services.spreadsheets.process_pending_syncs()
            except Exception:
                logger.exception("Error in background Google Sheets sync loop")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stopped.wait(), timeout=interval)
