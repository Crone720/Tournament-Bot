from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import disnake
from disnake import ui
from disnake.ext import commands

from core.constants import (
    DEFAULT_ACCENT_COLOR,
    BracketType,
    MatchFormat,
    RegistrationStatus,
    SyncTaskType,
    TournamentStatus,
    TournamentType,
)
from core.exceptions import PermissionDeniedError, TournamentBotError, ValidationError
from core.time_parser import format_time_pair, parse_datetime_input
from core.validators import (
    extract_spreadsheet_id,
    validate_channel_id,
    validate_hex_color,
    validate_team_size,
    validate_url,
)
from bot.checks.permissions import require_administrator
from bot.components.builders import (
    build_admin_menu_container,
    build_application_detail_container,
    build_applications_list_container,
    build_guild_settings_container,
    build_match_detail_container,
    build_matches_list_container,
    build_notice_container,
    build_public_tournament_container,
    build_tournament_detail_container,
    build_tournament_list_container,
    build_tournament_sheets_setup_container,
    build_wizard_container,
)
from bot.modals.forms import (
    build_access_policy_modal,
    build_guild_general_settings_modal,
    build_guild_sheets_settings_modal,
    build_match_dispute_modal,
    build_match_reschedule_modal,
    build_match_result_modal,
    build_open_registration_modal,
    build_team_size_modal,
    build_tournament_sheets_modal,
    build_winners_count_modal,
    build_wizard_step1_modal,
    build_wizard_step2_modal,
)

if TYPE_CHECKING:
    from bot.app import TournamentBot

logger = logging.getLogger(__name__)


async def _send_error(interaction: disnake.Interaction, message: str) -> None:
    components = build_notice_container("Ошибка", message, color=0xDC2626)
    try:
        if interaction.response.is_done():
            await interaction.followup.send(components=components, ephemeral=True)
        else:
            await interaction.response.send_message(components=components, ephemeral=True)
    except disnake.HTTPException:
        logger.debug("Failed to deliver error response to interaction %s", interaction.id)


async def _edit_or_send(
    interaction: disnake.Interaction,
    components: list[ui.Container],
) -> None:
    if interaction.response.is_done():
        await interaction.edit_original_response(components=components)
    else:
        await interaction.response.edit_message(components=components)


class AdministrationCog(commands.Cog):


    def __init__(self, bot: TournamentBot) -> None:
        self.bot = bot

    async def _check_access(self, interaction: disnake.Interaction) -> None:
        if interaction.guild is None:
            raise PermissionDeniedError("Команда доступна только на сервере Discord.")
        member = interaction.author
        is_owner = interaction.guild.owner_id == member.id
        is_admin = isinstance(member, disnake.Member) and bool(
            member.guild_permissions.administrator
        )
        allowed = await self.bot.services.guilds.check_user_access(
            interaction.guild.id,
            member.id,
            is_guild_owner=is_owner,
            is_discord_admin=is_admin,
            bot_owner_id=self.bot.services.settings.bot_owner_id,
        )
        if not allowed:
            raise PermissionDeniedError(
                "Доступ запрещён. У вас нет прав для управления турнирами на этом сервере."
            )

    def _render_guild_settings(self, gs, *, is_guild_owner: bool = False) -> list[ui.Container]:
        return build_guild_settings_container(
            gs,
            bot_default_sa_email=self.bot.services.sheets_client.service_account_email,
            bot_default_sheet_id=self.bot.services.sheets_client.default_spreadsheet_id or None,
            is_guild_owner=is_guild_owner,
        )

    async def _assert_tournament_in_guild(self, tournament_id: int, guild_id: int) -> None:
        t = await self.bot.services.tournaments.get_tournament(tournament_id)
        if t.guild_id != guild_id:
            raise PermissionDeniedError("Этот турнир принадлежит другому серверу Discord.")

    async def refresh_public_message(self, tournament_id: int) -> None:

        try:
            t = await self.bot.services.tournaments.get_tournament(tournament_id)
            if not t.published_channel_id or not t.published_message_id:
                return
            channel = self.bot.get_channel(t.published_channel_id)
            if channel is None:
                channel = await self.bot.fetch_channel(t.published_channel_id)
            if not isinstance(channel, (disnake.TextChannel, disnake.Thread)):
                return
            msg = await channel.fetch_message(t.published_message_id)
            reg_count = await self.bot.services.tournaments.count_active_registrations(t.id)
            winners = await self.bot.services.brackets.get_tournament_winners(t.id)
            await msg.edit(
                components=build_public_tournament_container(
                    t, reg_count=reg_count, winners=winners
                )
            )
        except Exception as exc:
            logger.warning(
                "Could not refresh public message for tournament #%s: %s", tournament_id, exc
            )


    @commands.slash_command(
        name="tournament",
        description="Управление киберспортивными турнирами",
        dm_permission=False,
    )
    async def tournament_group(self, inter: disnake.ApplicationCommandInteraction) -> None:
        pass

    @tournament_group.sub_command(
        name="menu",
        description="Открыть административное меню управления турнирами",
    )
    async def tournament_menu(self, inter: disnake.ApplicationCommandInteraction) -> None:
        try:
            await self._check_access(inter)
            assert inter.guild is not None
            await self.bot.services.guilds.ensure_guild(inter.guild.id, inter.guild.name)
            await inter.response.send_message(
                components=build_admin_menu_container(inter.guild.name),
                ephemeral=True,
            )
        except TournamentBotError as exc:
            await _send_error(inter, exc.message)


    @commands.Cog.listener("on_button_click")
    async def on_admin_button(self, inter: disnake.MessageInteraction) -> None:
        cid = inter.component.custom_id or ""
        if not cid.startswith(
            ("tb:menu:", "tb:wiz:", "tb:tourn:", "tb:app:", "tb:match:", "tb:cfg:")
        ):
            return

        async with self.bot.guard.acquire(inter.author.id, cid) as acquired:
            if not acquired:
                await inter.response.defer()
                return

            try:
                await self._check_access(inter)
                assert inter.guild is not None
                await self._dispatch_button(inter, cid)
            except TournamentBotError as exc:
                await _send_error(inter, exc.message)
            except disnake.HTTPException as exc:
                logger.warning("Discord API error in admin button %s: %s", cid, exc)
                await _send_error(inter, "Временная ошибка Discord API. Повторите попытку.")
            except Exception:
                logger.exception("Unhandled error in admin button %s", cid)
                await _send_error(inter, "Произошла внутренняя ошибка при обработке действия.")

    async def _dispatch_button(self, inter: disnake.MessageInteraction, cid: str) -> None:
        parts = cid.split(":")
        scope, action = parts[1], parts[2]
        guild = inter.guild
        assert guild is not None


        if scope == "menu":
            if action == "home":
                await _edit_or_send(inter, build_admin_menu_container(guild.name))
            elif action == "create":
                draft = self.bot.state.reset_wizard(guild.id, inter.author.id)
                await inter.response.send_modal(
                    build_wizard_step1_modal(
                        name=draft.name,
                        description=draft.description,
                        rules=draft.rules,
                        prize_pool=draft.prize_pool,
                    )
                )
            elif action == "list":
                page = int(parts[3]) if len(parts) > 3 else 1
                gs = await self.bot.services.guilds.get_settings(guild.id, guild.name)
                items, total = await self.bot.services.tournaments.list_tournaments(
                    guild.id, page=page, page_size=gs.tournaments_per_page
                )
                await _edit_or_send(
                    inter,
                    build_tournament_list_container(
                        items, page=page, page_size=gs.tournaments_per_page, total=total
                    ),
                )
            elif action == "settings":
                gs = await self.bot.services.guilds.get_settings(guild.id, guild.name)
                await _edit_or_send(
                    inter,
                    self._render_guild_settings(
                        gs, is_guild_owner=(guild.owner_id == inter.author.id)
                    ),
                )
            return


        if scope == "wiz":
            draft = self.bot.state.get_wizard(guild.id, inter.author.id)
            if action == "open_step2":
                color_hex = (
                    f"#{draft.embed_color:06X}" if draft.embed_color != DEFAULT_ACCENT_COLOR else ""
                )
                await inter.response.send_modal(
                    build_wizard_step2_modal(
                        top_image_url=draft.top_image_url or "",
                        bottom_image_url=draft.bottom_image_url or "",
                        thumbnail_url=draft.thumbnail_url or "",
                        embed_color=color_hex,
                    )
                )
            elif action == "skip_step2":
                draft.step = 3
                await _edit_or_send(inter, build_wizard_container(draft))
            elif action == "back":
                target_step = int(parts[3])
                if target_step == 1:
                    await inter.response.send_modal(
                        build_wizard_step1_modal(
                            name=draft.name,
                            description=draft.description,
                            rules=draft.rules,
                            prize_pool=draft.prize_pool,
                        )
                    )
                else:
                    draft.step = target_step
                    await _edit_or_send(inter, build_wizard_container(draft))
            elif action == "cancel":
                self.bot.state.clear_wizard(guild.id, inter.author.id)
                await _edit_or_send(inter, build_admin_menu_container(guild.name))
            elif action == "winners":
                await inter.response.send_modal(
                    build_winners_count_modal(
                        custom_id="tb:modal:wiz_winners",
                        current_count=draft.winners_count,
                    )
                )
            elif action == "save":
                if not (
                    draft.name
                    and draft.tournament_type
                    and draft.match_format
                    and draft.bracket_type
                ):
                    raise ValidationError(
                        "Заполните все обязательные этапы мастера перед сохранением."
                    )
                tournament = await self.bot.services.tournaments.create_tournament(
                    guild_id=guild.id,
                    guild_name=guild.name,
                    author_id=inter.author.id,
                    author_name=str(inter.author),
                    name=draft.name,
                    description=draft.description,
                    rules=draft.rules,
                    prize_pool=draft.prize_pool,
                    tournament_type=draft.tournament_type,
                    team_size=draft.team_size,
                    substitutes_count=draft.substitutes_count,
                    match_format=draft.match_format,
                    bracket_type=draft.bracket_type,
                    top_image_url=draft.top_image_url,
                    bottom_image_url=draft.bottom_image_url,
                    thumbnail_url=draft.thumbnail_url,
                    embed_color=draft.embed_color,
                    winners_count=draft.winners_count,
                )
                self.bot.state.clear_wizard(guild.id, inter.author.id)
                _, eff_email = await self.bot.services.spreadsheets.resolve_guild_sheets_context(
                    guild.id
                )
                await _edit_or_send(
                    inter,
                    build_tournament_sheets_setup_container(
                        tournament,
                        service_account_email=eff_email,
                        just_created=True,
                    ),
                )
            return


        if scope == "tourn":
            tid = int(parts[3])
            await self._assert_tournament_in_guild(tid, guild.id)
            if action == "open":
                t = await self.bot.services.tournaments.get_tournament(tid)
                cnt = await self.bot.services.tournaments.count_active_registrations(tid)
                await _edit_or_send(inter, build_tournament_detail_container(t, reg_count=cnt))
            elif action == "edit_basic":
                t = await self.bot.services.tournaments.get_tournament(tid)
                await inter.response.send_modal(
                    build_wizard_step1_modal(
                        name=t.name,
                        description=t.description,
                        rules=t.rules,
                        prize_pool=t.prize_pool,
                        custom_id=f"tb:modal:edit_basic:{tid}",
                        title="Редактирование турнира",
                    )
                )
            elif action == "edit_media":
                t = await self.bot.services.tournaments.get_tournament(tid)
                await inter.response.send_modal(
                    build_wizard_step2_modal(
                        top_image_url=t.top_image_url or "",
                        bottom_image_url=t.bottom_image_url or "",
                        thumbnail_url=t.thumbnail_url or "",
                        embed_color=f"#{t.embed_color:06X}",
                        custom_id=f"tb:modal:edit_media:{tid}",
                        title="Редактирование оформления",
                    )
                )
            elif action == "edit_cfg":
                t = await self.bot.services.tournaments.get_tournament(tid)
                await _edit_or_send(
                    inter,
                    [
                        ui.Container(
                            ui.TextDisplay(
                                f"## Параметры турнира — {t.name}\n"
                                "Выберите новый формат матчей или тип сетки."
                            ),
                            ui.ActionRow(
                                ui.StringSelect(
                                    custom_id=f"tb:tourn:set_format:{tid}",
                                    placeholder="Формат матчей",
                                    options=[
                                        disnake.SelectOption(
                                            label=fmt.value.upper(),
                                            value=fmt.value,
                                            default=t.match_format == fmt,
                                        )
                                        for fmt in MatchFormat
                                    ],
                                )
                            ),
                            ui.ActionRow(
                                ui.StringSelect(
                                    custom_id=f"tb:tourn:set_bracket:{tid}",
                                    placeholder="Тип турнирной сетки",
                                    options=[
                                        disnake.SelectOption(
                                            label=bt.value,
                                            value=bt.value,
                                            default=t.bracket_type == bt,
                                        )
                                        for bt in BracketType
                                    ],
                                )
                            ),
                            ui.ActionRow(
                                ui.Button(
                                    label=f"Кол-во победителей: {t.settings.winners_count if t.settings else 1}",
                                    style=disnake.ButtonStyle.primary,
                                    custom_id=f"tb:tourn:edit_winners:{tid}",
                                ),
                                ui.Button(
                                    label="Назад к турниру",
                                    style=disnake.ButtonStyle.secondary,
                                    custom_id=f"tb:tourn:open:{tid}",
                                ),
                            ),
                            accent_colour=disnake.Colour(t.embed_color),
                        )
                    ],
                )
            elif action == "edit_winners":
                t = await self.bot.services.tournaments.get_tournament(tid)
                cur = t.settings.winners_count if t.settings else 1
                await inter.response.send_modal(
                    build_winners_count_modal(
                        custom_id=f"tb:modal:edit_winners:{tid}",
                        current_count=cur,
                    )
                )
            elif action == "open_reg":
                await inter.response.send_modal(build_open_registration_modal(tid))
            elif action == "close_reg":
                t = await self.bot.services.tournaments.transition_status(
                    tid, TournamentStatus.REGISTRATION_CLOSED, inter.author.id
                )
                await self.refresh_public_message(tid)
                cnt = await self.bot.services.tournaments.count_active_registrations(tid)
                await _edit_or_send(inter, build_tournament_detail_container(t, reg_count=cnt))
            elif action == "start":
                await self.bot.services.brackets.generate_bracket(tid, inter.author.id)
                t = await self.bot.services.tournaments.get_tournament(tid)
                await self.refresh_public_message(tid)
                cnt = await self.bot.services.tournaments.count_active_registrations(tid)
                await _edit_or_send(inter, build_tournament_detail_container(t, reg_count=cnt))
            elif action == "complete":
                t = await self.bot.services.tournaments.transition_status(
                    tid, TournamentStatus.COMPLETED, inter.author.id
                )
                await self.refresh_public_message(tid)
                cnt = await self.bot.services.tournaments.count_active_registrations(tid)
                await _edit_or_send(inter, build_tournament_detail_container(t, reg_count=cnt))
            elif action == "cancel":
                t = await self.bot.services.tournaments.transition_status(
                    tid, TournamentStatus.CANCELLED, inter.author.id
                )
                await self.refresh_public_message(tid)
                cnt = await self.bot.services.tournaments.count_active_registrations(tid)
                await _edit_or_send(inter, build_tournament_detail_container(t, reg_count=cnt))
            elif action == "delete_ask":
                t = await self.bot.services.tournaments.get_tournament(tid)
                await _edit_or_send(
                    inter,
                    [
                        ui.Container(
                            ui.TextDisplay(
                                f"## Подтверждение удаления\n"
                                f"Вы уверены, что хотите безвозвратно удалить турнир **{t.name}** (`{t.public_code}`)?"
                            ),
                            ui.ActionRow(
                                ui.Button(
                                    label="Подтвердить удаление",
                                    style=disnake.ButtonStyle.danger,
                                    custom_id=f"tb:tourn:delete_confirm:{tid}",
                                ),
                                ui.Button(
                                    label="Отмена",
                                    style=disnake.ButtonStyle.secondary,
                                    custom_id=f"tb:tourn:open:{tid}",
                                ),
                            ),
                            accent_colour=disnake.Colour(0xDC2626),
                        )
                    ],
                )
            elif action == "delete_confirm":
                name = await self.bot.services.tournaments.delete_tournament(tid, inter.author.id)
                await _edit_or_send(
                    inter,
                    [
                        ui.Container(
                            ui.TextDisplay(f"## Турнир удалён\nТурнир **{name}** успешно удалён."),
                            ui.ActionRow(
                                ui.Button(
                                    label="К списку турниров",
                                    style=disnake.ButtonStyle.primary,
                                    custom_id="tb:menu:list:1",
                                )
                            ),
                            accent_colour=disnake.Colour(DEFAULT_ACCENT_COLOR),
                        )
                    ],
                )
            elif action == "apps":
                page = int(parts[4]) if len(parts) > 4 else 1
                t = await self.bot.services.tournaments.get_tournament(tid)
                regs = await self.bot.services.registrations.list_registrations(tid)
                await _edit_or_send(inter, build_applications_list_container(t, regs, page=page))
            elif action == "matches":
                page = int(parts[4]) if len(parts) > 4 else 1
                t = await self.bot.services.tournaments.get_tournament(tid)
                matches = await self.bot.services.brackets.list_matches(tid)
                await _edit_or_send(inter, build_matches_list_container(t, matches, page=page))
            elif action == "sheets_setup":
                t = await self.bot.services.tournaments.get_tournament(tid)
                _, eff_email = await self.bot.services.spreadsheets.resolve_guild_sheets_context(
                    guild.id
                )
                await _edit_or_send(
                    inter,
                    build_tournament_sheets_setup_container(
                        t,
                        service_account_email=eff_email,
                        just_created=False,
                    ),
                )
            elif action == "sheets_modal":
                await inter.response.send_modal(build_tournament_sheets_modal(tid))
            elif action == "sync":
                await inter.response.defer(ephemeral=True)
                if not self.bot.services.sheets_client.is_configured:
                    await inter.followup.send(
                        components=build_notice_container(
                            "Google Sheets не настроен",
                            "Укажите GOOGLE_SERVICE_ACCOUNT_FILE и GOOGLE_SPREADSHEET_ID в .env.",
                        ),
                        ephemeral=True,
                    )
                    return
                await self.bot.services.spreadsheets.sync_tournament(tid, SyncTaskType.FULL_SYNC)
                await inter.followup.send(
                    components=build_notice_container(
                        "Синхронизация завершена",
                        "Листы Applications, Participants и Bracket обновлены в Google Sheets.",
                        color=0x16A34A,
                    ),
                    ephemeral=True,
                )
            return


        if scope == "app":
            reg_id = int(parts[3])
            reg_check = await self.bot.services.registrations.get_registration(reg_id)
            await self._assert_tournament_in_guild(reg_check.tournament_id, guild.id)
            if action == "view":
                reg = await self.bot.services.registrations.get_registration(reg_id)
                await _edit_or_send(inter, build_application_detail_container(reg))
            elif action in {"accept", "reject", "dq", "restore"}:
                status_map = {
                    "accept": RegistrationStatus.ACCEPTED,
                    "reject": RegistrationStatus.REJECTED,
                    "dq": RegistrationStatus.DISQUALIFIED,
                    "restore": RegistrationStatus.PENDING,
                }
                reg = await self.bot.services.registrations.review_registration(
                    reg_id, status_map[action], inter.author.id
                )
                await self.refresh_public_message(reg.tournament_id)
                await _edit_or_send(inter, build_application_detail_container(reg))
            elif action == "edit":
                reg = await self.bot.services.registrations.get_registration(reg_id)
                await inter.response.send_modal(
                    ui.Modal(
                        title=f"Изменить заявку #{reg.id}",
                        custom_id=f"tb:modal:edit_app:{reg.id}",
                        components=[
                            ui.TextInput(
                                label="Имя",
                                custom_id="full_name",
                                value=reg.full_name,
                                required=True,
                            ),
                            ui.TextInput(
                                label="Возраст",
                                custom_id="age",
                                value=str(reg.age),
                                required=True,
                            ),
                            ui.TextInput(
                                label="Игровой ник",
                                custom_id="game_nick",
                                value=reg.game_nick,
                                required=True,
                            ),
                            ui.TextInput(
                                label="Ранг / MMR / ELO",
                                custom_id="rank_mmr",
                                value=reg.rank_mmr,
                                required=True,
                            ),
                            ui.TextInput(
                                label="Ссылка на профиль",
                                custom_id="profile_url",
                                value=reg.profile_url,
                                required=True,
                            ),
                        ],
                    )
                )
            return


        if scope == "match":
            mid = int(parts[3])
            m_check = await self.bot.services.brackets.get_match(mid)
            await self._assert_tournament_in_guild(m_check.tournament_id, guild.id)
            if action == "view":
                m = await self.bot.services.brackets.get_match(mid)
                await _edit_or_send(inter, build_match_detail_container(m))
            elif action == "start":
                m = await self.bot.services.brackets.start_match(mid, inter.author.id)
                await _edit_or_send(inter, build_match_detail_container(m))
            elif action == "result":
                m = await self.bot.services.brackets.get_match(mid)
                p1 = m.participant1.display_name if m.participant1 else "Участник 1"
                p2 = m.participant2.display_name if m.participant2 else "Участник 2"
                await inter.response.send_modal(build_match_result_modal(mid, p1, p2))
            elif action == "pause":
                m = await self.bot.services.brackets.get_match(mid)
                m = await self.bot.services.brackets.pause_match(
                    mid, inter.author.id, paused=not m.is_paused
                )
                await _edit_or_send(inter, build_match_detail_container(m))
            elif action == "reschedule":
                await inter.response.send_modal(build_match_reschedule_modal(mid))
            elif action == "dispute":
                await inter.response.send_modal(build_match_dispute_modal(mid))
            return


        if scope == "cfg":
            gs = await self.bot.services.guilds.get_settings(guild.id, guild.name)
            if action == "edit_general":
                await inter.response.send_modal(
                    build_guild_general_settings_modal(
                        per_page=gs.tournaments_per_page,
                        timezone_str=gs.default_timezone,
                        invite_hours=gs.invitation_expire_hours,
                        time_format=gs.time_display_format,
                    )
                )
            elif action == "edit_sheets":
                await inter.response.send_modal(
                    build_guild_sheets_settings_modal(
                        log_channel_id=gs.log_channel_id,
                        spreadsheet_id=gs.google_spreadsheet_id,
                    )
                )
            elif action == "access":
                if guild.owner_id != inter.author.id:
                    raise PermissionDeniedError(
                        "Только владелец сервера Discord может изменять права доступа к боту."
                    )
                await inter.response.send_modal(
                    build_access_policy_modal(
                        current_mode=gs.access_mode,
                        allowed_user_ids=gs.allowed_user_ids,
                    )
                )
            elif action == "reset_sa":
                updated = await self.bot.services.guilds.update_settings(
                    guild.id,
                    inter.author.id,
                    guild_name=guild.name,
                    clear_google_service_account=True,
                )
                await _edit_or_send(
                    inter,
                    self._render_guild_settings(
                        updated, is_guild_owner=(guild.owner_id == inter.author.id)
                    ),
                )
            elif action == "toggle":
                field_name = parts[3]
                current_val = bool(getattr(gs, field_name))
                updated = await self.bot.services.guilds.update_settings(
                    guild.id,
                    inter.author.id,
                    guild_name=guild.name,
                    **{field_name: not current_val},
                )
                await _edit_or_send(
                    inter,
                    self._render_guild_settings(
                        updated, is_guild_owner=(guild.owner_id == inter.author.id)
                    ),
                )


    @commands.Cog.listener("on_dropdown")
    async def on_admin_dropdown(self, inter: disnake.MessageInteraction) -> None:
        cid = inter.component.custom_id or ""
        if not cid.startswith(("tb:wiz:", "tb:tourn:set_")):
            return

        try:
            await self._check_access(inter)
            assert inter.guild is not None
            values = inter.values or []
            if not values:
                return
            val = values[0]

            if cid == "tb:wiz:type":
                draft = self.bot.state.get_wizard(inter.guild.id, inter.author.id)
                draft.tournament_type = TournamentType(val)
                if draft.tournament_type == TournamentType.SOLO:
                    draft.team_size = 1
                    draft.step = 4
                    await _edit_or_send(inter, build_wizard_container(draft))
                else:
                    await inter.response.send_modal(
                        build_team_size_modal(
                            draft.team_size if draft.team_size >= 2 else 5,
                            draft.substitutes_count,
                        )
                    )
            elif cid == "tb:wiz:format":
                draft = self.bot.state.get_wizard(inter.guild.id, inter.author.id)
                draft.match_format = MatchFormat(val)
                draft.step = 5
                await _edit_or_send(inter, build_wizard_container(draft))
            elif cid == "tb:wiz:bracket":
                draft = self.bot.state.get_wizard(inter.guild.id, inter.author.id)
                draft.bracket_type = BracketType(val)
                draft.step = 6
                await _edit_or_send(inter, build_wizard_container(draft))
            elif cid.startswith("tb:tourn:set_format:"):
                tid = int(cid.split(":")[3])
                t = await self.bot.services.tournaments.update_tournament(
                    tid, inter.author.id, match_format=MatchFormat(val)
                )
                cnt = await self.bot.services.tournaments.count_active_registrations(tid)
                await self.refresh_public_message(tid)
                await _edit_or_send(inter, build_tournament_detail_container(t, reg_count=cnt))
            elif cid.startswith("tb:tourn:set_bracket:"):
                tid = int(cid.split(":")[3])
                t = await self.bot.services.tournaments.update_tournament(
                    tid, inter.author.id, bracket_type=BracketType(val)
                )
                cnt = await self.bot.services.tournaments.count_active_registrations(tid)
                await self.refresh_public_message(tid)
                await _edit_or_send(inter, build_tournament_detail_container(t, reg_count=cnt))
        except TournamentBotError as exc:
            await _send_error(inter, exc.message)
        except Exception:
            logger.exception("Unhandled error in admin dropdown %s", cid)
            await _send_error(inter, "Не удалось обработать выбор.")


    @commands.Cog.listener("on_modal_submit")
    async def on_admin_modal(self, inter: disnake.ModalInteraction) -> None:
        cid = inter.custom_id
        if not cid.startswith(
            (
                "tb:modal:wiz_",
                "tb:modal:edit_",
                "tb:modal:open_reg:",
                "tb:modal:match_",
                "tb:modal:cfg_",
                "tb:modal:tourn_sheets:",
            )
        ):
            return

        try:
            await self._check_access(inter)
            assert inter.guild is not None
            v = inter.text_values

            if cid == "tb:modal:wiz_step1":
                draft = self.bot.state.get_wizard(inter.guild.id, inter.author.id)
                draft.name = v["name"].strip()
                draft.description = v["description"].strip()
                draft.rules = v["rules"].strip()
                draft.prize_pool = v["prize_pool"].strip().replace("\\n", "\n")
                draft.step = 2
                await inter.response.edit_message(components=build_wizard_container(draft))

            elif cid == "tb:modal:wiz_winners":
                draft = self.bot.state.get_wizard(inter.guild.id, inter.author.id)
                try:
                    wc = int(v["winners_count"].strip())
                except ValueError as exc:
                    raise ValidationError("Количество победителей должно быть целым числом.") from exc
                if not (1 <= wc <= 16):
                    raise ValidationError("Количество победителей должно быть от 1 до 16.")
                draft.winners_count = wc
                await inter.response.edit_message(components=build_wizard_container(draft))

            elif cid.startswith("tb:modal:edit_winners:"):
                tid = int(cid.split(":")[3])
                try:
                    wc = int(v["winners_count"].strip())
                except ValueError as exc:
                    raise ValidationError("Количество победителей должно быть целым числом.") from exc
                t = await self.bot.services.tournaments.update_tournament(
                    tid, inter.author.id, winners_count=wc
                )
                await self.refresh_public_message(tid)
                cnt = await self.bot.services.tournaments.count_active_registrations(tid)
                await inter.response.edit_message(
                    components=build_tournament_detail_container(t, reg_count=cnt)
                )

            elif cid == "tb:modal:wiz_step2":
                draft = self.bot.state.get_wizard(inter.guild.id, inter.author.id)
                draft.top_image_url = validate_url(
                    v.get("top_image_url", ""),
                    "Верхнее изображение",
                    optional=True,
                    require_image_hint=True,
                )
                draft.bottom_image_url = validate_url(
                    v.get("bottom_image_url", ""),
                    "Нижнее изображение",
                    optional=True,
                    require_image_hint=True,
                )
                draft.thumbnail_url = validate_url(
                    v.get("thumbnail_url", ""), "Thumbnail", optional=True, require_image_hint=True
                )
                color = validate_hex_color(v.get("embed_color", ""), optional=True)
                draft.embed_color = color if color is not None else DEFAULT_ACCENT_COLOR
                draft.step = 3
                await inter.response.edit_message(components=build_wizard_container(draft))

            elif cid == "tb:modal:wiz_team_size":
                draft = self.bot.state.get_wizard(inter.guild.id, inter.author.id)
                draft.team_size = validate_team_size(v["team_size"])
                raw_subs = v.get("substitutes_count", "0").strip() or "0"
                try:
                    subs = int(raw_subs)
                except ValueError as exc:
                    raise ValidationError("Количество запасных должно быть целым числом.") from exc
                if not (0 <= subs <= 10):
                    raise ValidationError("Количество запасных должно быть от 0 до 10.")
                draft.substitutes_count = subs
                draft.step = 4
                await inter.response.edit_message(components=build_wizard_container(draft))

            elif cid.startswith("tb:modal:edit_basic:"):
                tid = int(cid.split(":")[3])
                t = await self.bot.services.tournaments.update_tournament(
                    tid,
                    inter.author.id,
                    name=v["name"],
                    description=v["description"],
                    rules=v["rules"],
                    prize_pool=v["prize_pool"],
                )
                await self.refresh_public_message(tid)
                cnt = await self.bot.services.tournaments.count_active_registrations(tid)
                await inter.response.edit_message(
                    components=build_tournament_detail_container(t, reg_count=cnt)
                )

            elif cid.startswith("tb:modal:edit_media:"):
                tid = int(cid.split(":")[3])
                color = validate_hex_color(v.get("embed_color", ""), optional=True)
                t = await self.bot.services.tournaments.update_tournament(
                    tid,
                    inter.author.id,
                    top_image_url=v.get("top_image_url", ""),
                    bottom_image_url=v.get("bottom_image_url", ""),
                    thumbnail_url=v.get("thumbnail_url", ""),
                    embed_color=color if color is not None else DEFAULT_ACCENT_COLOR,
                )
                await self.refresh_public_message(tid)
                cnt = await self.bot.services.tournaments.count_active_registrations(tid)
                await inter.response.edit_message(
                    components=build_tournament_detail_container(t, reg_count=cnt)
                )

            elif cid.startswith("tb:modal:open_reg:"):
                tid = int(cid.split(":")[3])
                gs = await self.bot.services.guilds.get_settings(inter.guild.id, inter.guild.name)
                reg_end = parse_datetime_input(
                    v["registration_end"], default_tz=gs.default_timezone
                )
                start_at = parse_datetime_input(v["start_at"], default_tz=gs.default_timezone)
                channel_id = validate_channel_id(v["channel_id"])

                channel = inter.guild.get_channel(channel_id)
                if not isinstance(channel, (disnake.TextChannel, disnake.Thread)):
                    raise ValidationError("Указанный текстовый канал не найден на этом сервере.")

                t = await self.bot.services.tournaments.open_registration(
                    tid,
                    inter.author.id,
                    registration_end_at=reg_end,
                    start_at=start_at,
                    channel_id=channel_id,
                )
                cnt = await self.bot.services.tournaments.count_active_registrations(tid)
                pub_msg = await channel.send(
                    components=build_public_tournament_container(t, reg_count=cnt)
                )
                await self.bot.services.tournaments.set_published_message(
                    tid, channel_id, pub_msg.id
                )
                t = await self.bot.services.tournaments.get_tournament(tid)

                await inter.response.send_message(
                    components=build_notice_container(
                        "Приём заявок открыт",
                        f"Турнир опубликован в <#{channel_id}>.\n"
                        f"**Окончание регистрации:** {format_time_pair(reg_end)}\n"
                        f"**Начало турнира:** {format_time_pair(start_at)}",
                        color=0x16A34A,
                    ),
                    ephemeral=True,
                )

            elif cid.startswith("tb:modal:edit_app:"):
                reg_id = int(cid.split(":")[3])
                reg = await self.bot.services.registrations.edit_registration(
                    reg_id,
                    inter.author.id,
                    full_name=v["full_name"],
                    age=v["age"],
                    game_nick=v["game_nick"],
                    rank_mmr=v["rank_mmr"],
                    profile_url=v["profile_url"],
                )
                await inter.response.edit_message(
                    components=build_application_detail_container(reg)
                )

            elif cid.startswith("tb:modal:match_result:"):
                mid = int(cid.split(":")[3])
                try:
                    s1 = int(v["score_p1"].strip())
                    s2 = int(v["score_p2"].strip())
                except ValueError as exc:
                    raise ValidationError("Счёт должен состоять из целых чисел.") from exc
                m = await self.bot.services.brackets.report_result(
                    mid,
                    inter.author.id,
                    s1,
                    s2,
                    confirm=True,
                    comment=v.get("comment", "").strip() or None,
                )
                await self.refresh_public_message(m.tournament_id)
                await inter.response.edit_message(components=build_match_detail_container(m))

            elif cid.startswith("tb:modal:match_reschedule:"):
                mid = int(cid.split(":")[3])
                gs = await self.bot.services.guilds.get_settings(inter.guild.id, inter.guild.name)
                new_dt = parse_datetime_input(v["new_time"], default_tz=gs.default_timezone)
                m = await self.bot.services.brackets.reschedule_match(mid, inter.author.id, new_dt)
                await inter.response.edit_message(components=build_match_detail_container(m))

            elif cid.startswith("tb:modal:match_dispute:"):
                mid = int(cid.split(":")[3])
                m = await self.bot.services.brackets.mark_disputed(
                    mid, inter.author.id, reason=v["reason"].strip()
                )
                await inter.response.edit_message(components=build_match_detail_container(m))

            elif cid == "tb:modal:cfg_general":
                try:
                    per_page = int(v["tournaments_per_page"].strip())
                    inv_hours = int(v["invitation_expire_hours"].strip())
                except ValueError as exc:
                    raise ValidationError("Числовые настройки должны быть целыми числами.") from exc
                gs = await self.bot.services.guilds.update_settings(
                    inter.guild.id,
                    inter.author.id,
                    guild_name=inter.guild.name,
                    tournaments_per_page=per_page,
                    default_timezone=v["default_timezone"],
                    invitation_expire_hours=inv_hours,
                    time_display_format=v["time_display_format"].strip(),
                )
                await inter.response.edit_message(components=self._render_guild_settings(gs))

            elif cid.startswith("tb:modal:tourn_sheets:"):
                tid = int(cid.split(":")[3])
                await self._assert_tournament_in_guild(tid, inter.guild.id)
                sid = extract_spreadsheet_id(v["spreadsheet_url"])
                await inter.response.defer(ephemeral=True)

                sa_info, sa_email = (
                    await self.bot.services.spreadsheets.resolve_guild_sheets_context(
                        inter.guild.id
                    )
                )
                if sa_info is None and not self.bot.services.sheets_client.is_configured:
                    raise ValidationError("На сервере не настроен ключ Google Service Account.")

                try:
                    info = await self.bot.services.sheets_client.check_connection(
                        sid, sa_info=sa_info
                    )
                    await self.bot.services.tournaments.set_spreadsheet_id(
                        tid, inter.author.id, sid
                    )
                    await self.bot.services.spreadsheets.sync_tournament(
                        tid, SyncTaskType.FULL_SYNC, spreadsheet_id_override=sid
                    )
                except TournamentBotError as exc:
                    raise ValidationError(
                        f"Не удалось подключиться к таблице. Убедитесь, что вы добавили почту `{sa_email or 'Service Account'}` "
                        f"в редакторы (Editor) этой Google Таблицы.\n\nДетали: {exc.message}"
                    ) from exc

                t = await self.bot.services.tournaments.get_tournament(tid)
                await inter.edit_original_response(
                    components=[
                        ui.Container(
                            ui.TextDisplay(
                                f"## Google Таблица подключена\n"
                                f"**Турнир:** {t.name}\n"
                                f"**Таблица:** {info.get('title') or sid}\n"
                                f"**Ссылка:** https://docs.google.com/spreadsheets/d/{sid}/edit\n\n"
                                "Листы `Applications`, `Participants` и `Bracket` автоматически созданы, "
                                "оформлены и привязаны к этому турниру."
                            ),
                            ui.ActionRow(
                                ui.Button(
                                    label="Открыть карточку турнира",
                                    style=disnake.ButtonStyle.primary,
                                    custom_id=f"tb:tourn:open:{tid}",
                                ),
                                ui.Button(
                                    label="К списку турниров",
                                    style=disnake.ButtonStyle.secondary,
                                    custom_id="tb:menu:list:1",
                                ),
                            ),
                            accent_colour=disnake.Colour(0x16A34A),
                        )
                    ]
                )

            elif cid == "tb:modal:cfg_access":
                if inter.guild.owner_id != inter.author.id:
                    raise PermissionDeniedError(
                        "Только владелец сервера Discord может изменять права доступа к боту."
                    )
                mode = v["access_mode"].strip().lower()
                raw_ids = v.get("allowed_user_ids", "").strip()
                parsed_ids: list[int] = []
                if raw_ids:
                    for token in raw_ids.replace("\n", ",").split(","):
                        tok = token.strip().lstrip("<@!").rstrip(">")
                        if not tok:
                            continue
                        if not tok.isdigit():
                            raise ValidationError(f"Некорректный Discord User ID: «{tok}».")
                        parsed_ids.append(int(tok))
                gs = await self.bot.services.guilds.update_access_policy(
                    inter.guild.id,
                    inter.author.id,
                    is_guild_owner=True,
                    guild_name=inter.guild.name,
                    access_mode=mode,
                    allowed_user_ids=parsed_ids,
                )
                await inter.response.edit_message(
                    components=self._render_guild_settings(gs, is_guild_owner=True)
                )

            elif cid == "tb:modal:cfg_sheets":
                raw_ch = v.get("log_channel_id", "").strip()
                clear_ch = not raw_ch
                ch_id = validate_channel_id(raw_ch) if raw_ch else None
                raw_sheet = v.get("google_spreadsheet_id", "").strip()
                resolved_sid = extract_spreadsheet_id(raw_sheet) if raw_sheet else ""


                sa_json_payload: str | None = v.get("sa_json_text", "").strip() or None
                resolved_map = getattr(inter, "resolved_values", None) or {}
                uploaded = resolved_map.get("sa_json_file")
                if uploaded:
                    attachments = (
                        list(uploaded.values())
                        if isinstance(uploaded, dict)
                        else (list(uploaded) if isinstance(uploaded, (list, tuple)) else [uploaded])
                    )
                    if attachments:
                        att = attachments[0]
                        if getattr(att, "size", 0) > 64 * 1024:
                            raise ValidationError("Файл JSON слишком большой (максимум 64 КБ).")
                        raw_bytes = await att.read()
                        try:
                            sa_json_payload = raw_bytes.decode("utf-8")
                        except UnicodeDecodeError as exc:
                            raise ValidationError(
                                "Файл ключа должен быть в кодировке UTF-8 (.json)."
                            ) from exc

                gs = await self.bot.services.guilds.update_settings(
                    inter.guild.id,
                    inter.author.id,
                    guild_name=inter.guild.name,
                    log_channel_id=ch_id,
                    clear_log_channel=clear_ch,
                    google_spreadsheet_id=resolved_sid,
                    google_service_account_json=sa_json_payload,
                )
                await inter.response.edit_message(components=self._render_guild_settings(gs))

        except TournamentBotError as exc:
            await _send_error(inter, exc.message)
        except Exception:
            logger.exception("Unhandled error in admin modal %s", cid)
            await _send_error(inter, "Не удалось сохранить данные формы.")


def setup(bot: TournamentBot) -> None:
    bot.add_cog(AdministrationCog(bot))
