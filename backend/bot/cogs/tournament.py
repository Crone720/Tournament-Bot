from __future__ import annotations

import logging
import secrets
from pathlib import Path
from typing import TYPE_CHECKING

import disnake
from disnake import ui
from disnake.ext import commands

from core.constants import TournamentStatus, TournamentType
from core.exceptions import TournamentBotError, ValidationError
from core.validators import validate_age, validate_timezone_str, validate_url
from bot.components.builders import (
    build_bracket_view_container,
    build_dm_invitation_container,
    build_notice_container,
    build_reg_step2_container,
    build_team_dashboard_container,
)
from bot.components.state import RegistrationDraft
from bot.modals.forms import (
    build_field_fix_modal,
    build_member_tag_modal,
    build_registration_part1_modal,
    build_registration_part2_modal,
    build_team_avatar_modal,
)
from services.registration_service import REJECTABLE_FIELDS, RegistrationService

if TYPE_CHECKING:
    from bot.app import TournamentBot
    from bot.cogs.administration import AdministrationCog

logger = logging.getLogger(__name__)


async def _send_error(inter: disnake.Interaction, message: str) -> None:
    components = build_notice_container("Ошибка", message, color=0xDC2626)
    try:
        if inter.response.is_done():
            await inter.followup.send(components=components, ephemeral=True)
        else:
            await inter.response.send_message(components=components, ephemeral=True)
    except disnake.HTTPException:
        pass


class TournamentCog(commands.Cog):


    def __init__(self, bot: TournamentBot) -> None:
        self.bot = bot

    async def _refresh_public(self, tournament_id: int) -> None:
        admin_cog: AdministrationCog | None = self.bot.get_cog("AdministrationCog")
        if admin_cog is not None:
            await admin_cog.refresh_public_message(tournament_id)

    async def _notify_user(self, user_id: int, text: str) -> None:
        try:
            user = self.bot.get_user(user_id) or await self.bot.fetch_user(user_id)
            await user.send(components=build_notice_container("Уведомление турнира", text))
        except (disnake.Forbidden, disnake.HTTPException):
            logger.debug("Could not send DM notification to user %s", user_id)


    @commands.Cog.listener("on_button_click")
    async def on_player_button(self, inter: disnake.MessageInteraction) -> None:
        cid = inter.component.custom_id or ""
        if not cid.startswith(("tb:pub:", "tb:reg:", "tb:team:", "tb:inv:", "tb:fix:")):
            return

        async with self.bot.guard.acquire(inter.author.id, cid) as acquired:
            if not acquired:
                await inter.response.defer()
                return
            try:
                await self._dispatch_button(inter, cid)
            except TournamentBotError as exc:
                await _send_error(inter, exc.message)
            except disnake.HTTPException as exc:
                logger.warning("Discord HTTP error in player button %s: %s", cid, exc)
                await _send_error(inter, "Временная ошибка Discord API. Повторите попытку.")
            except Exception:
                logger.exception("Unhandled error in player button %s", cid)
                await _send_error(inter, "Произошла внутренняя ошибка.")

    async def _dispatch_button(self, inter: disnake.MessageInteraction, cid: str) -> None:
        parts = cid.split(":")
        scope, action = parts[1], parts[2]


        if scope == "pub":
            tid = int(parts[3])
            t = await self.bot.services.tournaments.get_tournament(tid)

            if action == "rules":
                await inter.response.send_message(
                    components=build_notice_container(
                        f"Правила — {t.name}", t.rules, color=t.embed_color
                    ),
                    ephemeral=True,
                )
            elif action == "bracket":
                bracket = await self.bot.services.brackets.get_active_bracket(tid)
                await inter.response.send_message(
                    components=build_bracket_view_container(t, bracket),
                    ephemeral=True,
                )
            elif action == "join":
                if t.status != TournamentStatus.REGISTRATION_OPEN:
                    raise ValidationError("Приём заявок на этот турнир сейчас закрыт.")

                if t.tournament_type == TournamentType.GROUP:
                    existing_team = await self.bot.services.teams.get_user_team(
                        tid, inter.author.id
                    )
                    if existing_team is not None:
                        pending = await self.bot.services.invitations.list_pending_for_team(
                            existing_team.id
                        )
                        await inter.response.send_message(
                            components=build_team_dashboard_container(
                                existing_team, t, pending_invites=pending
                            ),
                            ephemeral=True,
                        )
                        return
                    await inter.response.send_modal(
                        build_registration_part1_modal(
                            custom_id=f"tb:modal:reg_group_p1:{tid}",
                            title="Создание команды — Шаг 1",
                            include_team_name=True,
                        )
                    )
                else:
                    await inter.response.send_modal(
                        build_registration_part1_modal(
                            custom_id=f"tb:modal:reg_solo_p1:{tid}",
                            title="Регистрация — Шаг 1",
                            include_team_name=False,
                        )
                    )
            return


        if scope == "reg":
            tid = int(parts[3])
            draft = self.bot.state.get_reg_draft(tid, inter.author.id)
            if draft is None:
                raise ValidationError(
                    "Сессия заполнения анкеты истекла. Нажмите «Участвовать» ещё раз."
                )
            t = await self.bot.services.tournaments.get_tournament(tid)

            if action == "open_part2":
                await inter.response.send_modal(
                    build_registration_part2_modal(
                        custom_id=f"tb:modal:reg_p2:{tid}",
                        title="Регистрация — Шаг 2",
                        profile_url=draft.profile_url,
                        rank_mmr=draft.rank_mmr,
                        include_rules_checkbox=True,
                    )
                )
            elif action == "toggle_rules":
                draft.agreed_to_rules = not draft.agreed_to_rules
                await inter.response.edit_message(
                    components=build_reg_step2_container(draft, t.name)
                )
            elif action == "confirm":
                if draft.mode == "solo":
                    reg = await self.bot.services.registrations.register_solo(
                        tournament_id=tid,
                        user_id=inter.author.id,
                        username=str(inter.author),
                        full_name=draft.full_name,
                        age=draft.age,
                        game_nick=draft.game_nick,
                        timezone_str=draft.timezone_str,
                        profile_url=draft.profile_url,
                        rank_mmr=draft.rank_mmr,
                        agreed_to_rules=draft.agreed_to_rules,
                    )
                    self.bot.state.clear_reg_draft(tid, inter.author.id)
                    await self._refresh_public(tid)
                    await inter.response.edit_message(
                        components=build_notice_container(
                            "Заявка принята в обработку",
                            f"Ваша заявка **#{reg.id}** на турнир **{t.name}** успешно зарегистрирована.",
                            color=0x16A34A,
                        )
                    )
                elif draft.mode == "group":
                    team = await self.bot.services.teams.create_team_with_captain(
                        tournament_id=tid,
                        captain_user_id=inter.author.id,
                        captain_username=str(inter.author),
                        team_name=draft.team_name,
                        full_name=draft.full_name,
                        age=draft.age,
                        game_nick=draft.game_nick,
                        timezone_str=draft.timezone_str,
                        profile_url=draft.profile_url,
                        rank_mmr=draft.rank_mmr,
                        agreed_to_rules=draft.agreed_to_rules,
                    )
                    self.bot.state.clear_reg_draft(tid, inter.author.id)
                    await self._refresh_public(tid)
                    await inter.response.edit_message(
                        components=build_team_dashboard_container(team, t, pending_invites=[])
                    )
            return


        if scope == "team":
            team_id = int(parts[3])
            team = await self.bot.services.teams.get_team(team_id)
            t = await self.bot.services.tournaments.get_tournament(team.tournament_id)

            if action == "view":
                pending = await self.bot.services.invitations.list_pending_for_team(team_id)
                await inter.response.edit_message(
                    components=build_team_dashboard_container(team, t, pending_invites=pending)
                )
            elif action == "invite_pick":
                if team.captain_user_id != inter.author.id:
                    raise ValidationError("Только капитан команды может приглашать игроков.")
                await inter.response.send_message(
                    components=[
                        ui.Container(
                            ui.TextDisplay(
                                f"## Приглашение в команду «{team.name}»\n"
                                "Выберите пользователя Discord для отправки приглашения в личные сообщения."
                            ),
                            ui.ActionRow(
                                ui.UserSelect(
                                    custom_id=f"tb:team:invite_select:{team_id}",
                                    placeholder="Выберите игрока",
                                    min_values=1,
                                    max_values=1,
                                )
                            ),
                            accent_colour=disnake.Colour(t.embed_color),
                        )
                    ],
                    ephemeral=True,
                )
            elif action == "cancel_inv_pick":
                if team.captain_user_id != inter.author.id:
                    raise ValidationError("Только капитан команды может отменять приглашения.")
                pending = await self.bot.services.invitations.list_pending_for_team(team_id)
                if not pending:
                    raise ValidationError("Нет активных приглашений для отмены.")
                await inter.response.send_message(
                    components=[
                        ui.Container(
                            ui.TextDisplay(
                                "## Отмена приглашения\nВыберите приглашение для отмены."
                            ),
                            ui.ActionRow(
                                ui.StringSelect(
                                    custom_id=f"tb:team:cancel_inv_select:{team_id}",
                                    placeholder="Выберите приглашение",
                                    options=[
                                        disnake.SelectOption(
                                            label=f"{inv.invitee_username} (#{inv.id})",
                                            value=str(inv.id),
                                        )
                                        for inv in pending[:25]
                                    ],
                                )
                            ),
                        )
                    ],
                    ephemeral=True,
                )
            elif action == "tag_pick":
                if team.captain_user_id != inter.author.id:
                    raise ValidationError("Только капитан команды может задавать теги игрокам.")
                await inter.response.send_message(
                    components=[
                        ui.Container(
                            ui.TextDisplay(
                                f"## Тег игрока — «{team.name}»\n"
                                "Выберите участника, которому хотите задать тег (например, `Support 4`)."
                            ),
                            ui.ActionRow(
                                ui.StringSelect(
                                    custom_id=f"tb:team:tag_select:{team_id}",
                                    placeholder="Выберите игрока",
                                    options=[
                                        disnake.SelectOption(
                                            label=f"{m.game_nick} ({m.role_tag or 'без тега'})"[:100],
                                            value=str(m.user_id),
                                        )
                                        for m in team.members[:25]
                                    ],
                                )
                            ),
                            accent_colour=disnake.Colour(t.embed_color),
                        )
                    ],
                    ephemeral=True,
                )
            elif action == "kick_pick":
                if team.captain_user_id != inter.author.id:
                    raise ValidationError("Только капитан команды может исключать игроков.")
                kickable = [m for m in team.members if m.user_id != team.captain_user_id]
                if not kickable:
                    raise ValidationError("В команде нет других игроков для исключения.")
                await inter.response.send_message(
                    components=[
                        ui.Container(
                            ui.TextDisplay(
                                f"## Исключить игрока — «{team.name}»\n"
                                "Выберите участника для исключения из состава команды."
                            ),
                            ui.ActionRow(
                                ui.StringSelect(
                                    custom_id=f"tb:team:kick_select:{team_id}",
                                    placeholder="Выберите игрока",
                                    options=[
                                        disnake.SelectOption(
                                            label=f"{m.game_nick} (@{m.username})"[:100],
                                            value=str(m.user_id),
                                        )
                                        for m in kickable[:25]
                                    ],
                                )
                            ),
                            accent_colour=disnake.Colour(0xDC2626),
                        )
                    ],
                    ephemeral=True,
                )
            elif action == "avatar_modal":
                if team.captain_user_id != inter.author.id:
                    raise ValidationError("Только капитан может изменять аватар команды.")
                await inter.response.send_modal(
                    build_team_avatar_modal(team_id, team.avatar_url or "")
                )
            elif action == "leave":
                remaining, disbanded = await self.bot.services.teams.leave_team(
                    team_id, inter.author.id
                )
                await self._refresh_public(t.id)
                if disbanded:
                    await inter.response.edit_message(
                        components=build_notice_container(
                            "Команда расформирована",
                            f"Вы покинули команду «{team.name}». Так как участников не осталось, заявка отозвана.",
                        )
                    )
                else:
                    await inter.response.edit_message(
                        components=build_notice_container(
                            "Вы покинули команду",
                            f"Вы вышли из состава команды «{team.name}».",
                        )
                    )
            return


        if scope == "inv":
            inv_id = int(parts[3])
            if action == "accept":
                inv = await self.bot.services.invitations.validate_for_acceptance(
                    inv_id, inter.author.id
                )
                await inter.response.send_modal(
                    build_registration_part1_modal(
                        custom_id=f"tb:modal:inv_p1:{inv.id}",
                        title="Вступление в команду — Шаг 1",
                        include_team_name=True,
                        fixed_team_name=inv.team.name,
                    )
                )
            elif action == "decline":
                inv = await self.bot.services.invitations.decline_invitation(
                    inv_id, inter.author.id
                )
                await inter.response.edit_message(
                    components=build_notice_container(
                        "Приглашение отклонено",
                        f"Вы отклонили приглашение в команду **«{inv.team.name}»**.",
                    )
                )
                await self._notify_user(
                    inv.inviter_user_id,
                    f"Игрок <@{inter.author.id}> отклонил приглашение в команду «{inv.team.name}».",
                )
            return


        if scope == "fix" and action == "open":
            reg_id = int(parts[3])
            field_key = parts[4]
            reg = await self.bot.services.registrations.get_registration(reg_id)
            if reg.user_id != inter.author.id:
                raise ValidationError("Исправлять заявку может только капитан / автор заявки.")
            field_label = REJECTABLE_FIELDS.get(field_key, field_key)
            current_val = RegistrationService.get_field_current_value(reg, field_key)
            await inter.response.send_modal(
                build_field_fix_modal(reg_id, field_key, field_label, current_val)
            )


    @commands.Cog.listener("on_dropdown")
    async def on_player_dropdown(self, inter: disnake.MessageInteraction) -> None:
        cid = inter.component.custom_id or ""
        if not cid.startswith("tb:team:"):
            return

        try:
            parts = cid.split(":")
            action = parts[2]
            team_id = int(parts[3])

            if action == "invite_select":
                resolved_users = getattr(inter.resolved_values, "__iter__", None)
                target_user = None
                if resolved_users is not None:
                    users_list = list(inter.resolved_values)
                    if users_list:
                        target_user = users_list[0]
                if target_user is None and inter.values:
                    target_user = await self.bot.fetch_user(int(inter.values[0]))
                if target_user is None or target_user.bot:
                    raise ValidationError("Нельзя пригласить бота или некорректного пользователя.")

                team = await self.bot.services.teams.get_team(team_id)
                t = await self.bot.services.tournaments.get_tournament(team.tournament_id)

                inv = await self.bot.services.invitations.create_invitation(
                    team_id=team_id,
                    inviter_user_id=inter.author.id,
                    invitee_user_id=target_user.id,
                    invitee_username=str(target_user),
                )

                try:
                    dm_msg = await target_user.send(
                        components=build_dm_invitation_container(
                            inv, tournament_name=t.name, team_name=team.name
                        )
                    )
                    await self.bot.services.invitations.attach_dm_message(
                        inv.id, dm_msg.channel.id, dm_msg.id
                    )
                except disnake.Forbidden:
                    await self.bot.services.invitations.cancel_invitation(inv.id, inter.author.id)
                    raise ValidationError(
                        f"Не удалось отправить ЛС пользователю <@{target_user.id}> — у него закрыты личные сообщения."
                    ) from None

                await inter.response.edit_message(
                    components=build_notice_container(
                        "Приглашение отправлено",
                        f"Игроку <@{target_user.id}> отправлено приглашение в команду **«{team.name}»**.",
                        color=0x16A34A,
                    )
                )

            elif action == "cancel_inv_select":
                inv_id = int(inter.values[0])
                inv = await self.bot.services.invitations.cancel_invitation(inv_id, inter.author.id)
                await inter.response.edit_message(
                    components=build_notice_container(
                        "Приглашение отменено",
                        f"Приглашение #{inv.id} для <@{inv.invitee_user_id}> отменено.",
                    )
                )
            elif action == "tag_select":
                target_uid = int(inter.values[0])
                team = await self.bot.services.teams.get_team(team_id)
                member = next((m for m in team.members if m.user_id == target_uid), None)
                cur_tag = (member.role_tag or "") if member else ""
                await inter.response.send_modal(
                    build_member_tag_modal(team_id, target_uid, cur_tag)
                )
            elif action == "kick_select":
                target_uid = int(inter.values[0])
                updated_team, kicked_nick = await self.bot.services.teams.kick_member(
                    team_id, inter.author.id, target_uid
                )
                t = await self.bot.services.tournaments.get_tournament(updated_team.tournament_id)
                await self._notify_user(
                    target_uid,
                    f"Капитан исключил вас из команды **«{updated_team.name}»** турнира **«{t.name}»**.",
                )
                await inter.response.edit_message(
                    components=build_notice_container(
                        "Игрок исключён",
                        f"Участник **{kicked_nick}** (<@{target_uid}>) исключён из команды «{updated_team.name}».",
                    )
                )
        except TournamentBotError as exc:
            await _send_error(inter, exc.message)
        except Exception:
            logger.exception("Unhandled error in player dropdown %s", cid)
            await _send_error(inter, "Не удалось выполнить операцию.")


    @commands.Cog.listener("on_modal_submit")
    async def on_player_modal(self, inter: disnake.ModalInteraction) -> None:
        cid = inter.custom_id
        if not cid.startswith(
            ("tb:modal:reg_", "tb:modal:inv_", "tb:modal:team_", "tb:modal:fix_field:")
        ):
            return

        try:
            v = inter.text_values

            if cid.startswith("tb:modal:reg_solo_p1:"):
                tid = int(cid.split(":")[3])
                t = await self.bot.services.tournaments.get_tournament(tid)
                draft = RegistrationDraft(
                    tournament_id=tid,
                    user_id=inter.author.id,
                    mode="solo",
                    full_name=v["full_name"].strip(),
                    age=validate_age(v["age"]),
                    game_nick=v["game_nick"].strip(),
                    timezone_str=validate_timezone_str(v["timezone"]),
                    profile_url=validate_url(v["profile_url"], "Профиль", optional=False) or "",
                )
                self.bot.state.set_reg_draft(draft)
                await inter.response.send_message(
                    components=build_reg_step2_container(draft, t.name),
                    ephemeral=True,
                )

            elif cid.startswith("tb:modal:reg_group_p1:"):
                tid = int(cid.split(":")[3])
                t = await self.bot.services.tournaments.get_tournament(tid)
                draft = RegistrationDraft(
                    tournament_id=tid,
                    user_id=inter.author.id,
                    mode="group",
                    team_name=v["team_name"].strip(),
                    full_name=v["full_name"].strip(),
                    age=validate_age(v["age"]),
                    game_nick=v["game_nick"].strip(),
                    timezone_str=validate_timezone_str(v["timezone"]),
                )
                self.bot.state.set_reg_draft(draft)
                await inter.response.send_message(
                    components=build_reg_step2_container(draft, t.name),
                    ephemeral=True,
                )

            elif cid.startswith("tb:modal:reg_p2:"):
                tid = int(cid.split(":")[3])
                draft = self.bot.state.get_reg_draft(tid, inter.author.id)
                if draft is None:
                    raise ValidationError("Сессия анкеты истекла. Начните регистрацию заново.")
                t = await self.bot.services.tournaments.get_tournament(tid)

                draft.profile_url = validate_url(v["profile_url"], "Профиль", optional=False) or ""
                draft.rank_mmr = v["rank_mmr"].strip()

                raw_modal_values = getattr(inter, "values", {}) or {}
                if "agreed_to_rules" in raw_modal_values:
                    draft.agreed_to_rules = bool(raw_modal_values["agreed_to_rules"])
                await inter.response.edit_message(
                    components=build_reg_step2_container(draft, t.name)
                )

            elif cid.startswith("tb:modal:inv_p1:"):
                inv_id = int(cid.split(":")[3])
                inv = await self.bot.services.invitations.validate_for_acceptance(
                    inv_id, inter.author.id
                )
                draft = RegistrationDraft(
                    tournament_id=inv.tournament_id,
                    user_id=inter.author.id,
                    mode="invite",
                    invitation_id=inv.id,

                    team_name=inv.team.name,
                    full_name=v["full_name"].strip(),
                    age=validate_age(v["age"]),
                    game_nick=v["game_nick"].strip(),
                    timezone_str=validate_timezone_str(v["timezone"]),
                )
                self.bot.state.set_reg_draft(draft)
                await inter.response.send_message(
                    components=[
                        ui.Container(
                            ui.TextDisplay(
                                f"## Вступление в команду «{inv.team.name}» — Шаг 2\n"
                                "Нажмите кнопку ниже, чтобы указать ссылку на профиль и ранг / MMR / ELO."
                            ),
                            ui.ActionRow(
                                ui.Button(
                                    label="Завершить анкету",
                                    style=disnake.ButtonStyle.primary,
                                    custom_id=f"tb:inv:finish_modal:{inv.id}",
                                )
                            ),
                        )
                    ],
                    ephemeral=True,
                )

            elif cid.startswith("tb:modal:inv_p2:"):
                inv_id = int(cid.split(":")[3])
                inv = await self.bot.services.invitations.validate_for_acceptance(
                    inv_id, inter.author.id
                )
                draft = self.bot.state.get_reg_draft(inv.tournament_id, inter.author.id)
                if draft is None:
                    raise ValidationError("Сессия анкеты истекла. Нажмите «Принять» ещё раз.")

                profile_url = validate_url(v["profile_url"], "Профиль", optional=False) or ""
                rank_mmr = v["rank_mmr"].strip()
                accepted_inv, team = await self.bot.services.invitations.accept_invitation(
                    invitation_id=inv_id,
                    invitee_user_id=inter.author.id,
                    invitee_username=str(inter.author),
                    full_name=draft.full_name,
                    age=draft.age,
                    game_nick=draft.game_nick,
                    timezone_str=draft.timezone_str,
                    profile_url=profile_url,
                    rank_mmr=rank_mmr,
                )
                self.bot.state.clear_reg_draft(inv.tournament_id, inter.author.id)
                await self._refresh_public(inv.tournament_id)
                await inter.response.edit_message(
                    components=build_notice_container(
                        "Вы вступили в команду",
                        f"Вы успешно добавлены в команду **«{team.name}»** ({len(team.members)}/{team.max_members}).",
                        color=0x16A34A,
                    )
                )
                await self._notify_user(
                    accepted_inv.inviter_user_id,
                    f"Игрок <@{inter.author.id}> принял приглашение в команду «{team.name}».",
                )

            elif cid.startswith("tb:modal:team_tag:"):
                parts = cid.split(":")
                team_id, target_uid = int(parts[3]), int(parts[4])
                role_tag = v.get("role_tag", "").strip()
                team = await self.bot.services.teams.set_member_role_tag(
                    team_id, inter.author.id, target_uid, role_tag
                )
                await inter.response.edit_message(
                    components=build_notice_container(
                        "Тег обновлён",
                        f"Для <@{target_uid}> в команде «{team.name}» установлен тег: "
                        f"**{role_tag or 'убран'}**.",
                        color=0x16A34A,
                    )
                )

            elif cid.startswith("tb:modal:team_avatar:"):
                team_id = int(cid.split(":")[3])
                avatar_url = v.get("avatar_url", "").strip()
                resolved_map = getattr(inter, "resolved_values", None) or {}
                uploaded = resolved_map.get("team_avatar_file")
                if uploaded:
                    attachments = (
                        list(uploaded.values())
                        if isinstance(uploaded, dict)
                        else (list(uploaded) if isinstance(uploaded, (list, tuple)) else [uploaded])
                    )
                    if attachments:
                        att = attachments[0]
                        ext = Path(att.filename).suffix.lower()
                        if ext not in {".png", ".jpg", ".jpeg", ".gif"}:
                            raise ValidationError(
                                "Допустимы только изображения .png, .jpg, .jpeg или .gif."
                            )
                        if getattr(att, "size", 0) > 5 * 1024 * 1024:
                            raise ValidationError("Размер аватара не должен превышать 5 МБ.")
                        raw_bytes = await att.read()
                        uploads_dir = Path("uploads/teams")
                        uploads_dir.mkdir(parents=True, exist_ok=True)
                        fname = f"team_{team_id}_{secrets.token_hex(6)}{ext}"
                        (uploads_dir / fname).write_bytes(raw_bytes)
                        base = self.bot.services.settings.web_base_url.rstrip("/")
                        avatar_url = f"{base}/uploads/teams/{fname}"

                if not avatar_url:
                    raise ValidationError("Укажите ссылку на изображение или прикрепите файл.")
                team = await self.bot.services.teams.set_team_avatar(
                    team_id, inter.author.id, avatar_url
                )
                t = await self.bot.services.tournaments.get_tournament(team.tournament_id)
                pending = await self.bot.services.invitations.list_pending_for_team(team.id)
                await inter.response.edit_message(
                    components=build_team_dashboard_container(team, t, pending_invites=pending)
                )

            elif cid.startswith("tb:modal:fix_field:"):
                parts = cid.split(":")
                reg_id, field_key = int(parts[3]), parts[4]
                new_value = v["new_value"].strip()
                reg = await self.bot.services.registrations.apply_field_fix(
                    reg_id, inter.author.id, field_key, new_value
                )
                label = REJECTABLE_FIELDS.get(field_key, field_key)
                await inter.response.edit_message(
                    components=build_notice_container(
                        "Заявка исправлена и подана повторно",
                        f"Пункт **«{label}»** обновлён. Заявка #{reg.id} автоматически отправлена организатору на повторную проверку.",
                        color=0x16A34A,
                    )
                )

        except TournamentBotError as exc:
            await _send_error(inter, exc.message)
        except Exception:
            logger.exception("Unhandled error in player modal %s", cid)
            await _send_error(inter, "Не удалось обработать анкету.")

    @commands.Cog.listener("on_button_click")
    async def on_invite_finish_button(self, inter: disnake.MessageInteraction) -> None:
        cid = inter.component.custom_id or ""
        if not cid.startswith("tb:inv:finish_modal:"):
            return
        inv_id = int(cid.split(":")[3])
        await inter.response.send_modal(
            build_registration_part2_modal(
                custom_id=f"tb:modal:inv_p2:{inv_id}",
                title="Вступление в команду — Шаг 2",
                include_rules_checkbox=False,
            )
        )


def setup(bot: TournamentBot) -> None:
    bot.add_cog(TournamentCog(bot))
