from __future__ import annotations

import math

import disnake
from disnake import ui
from core.constants import (
    BRACKET_TYPE_LABELS,
    DEFAULT_ACCENT_COLOR,
    LOCKED_STRUCTURE_STATUSES,
    MATCH_FORMAT_LABELS,
    MATCH_STATUS_LABELS,
    REGISTRATION_STATUS_LABELS,
    STATUS_LABELS,
    TOURNAMENT_TYPE_LABELS,
    BracketType,
    MatchFormat,
    TournamentStatus,
    TournamentType,
)
from core.time_parser import format_time_pair, to_discord_timestamp
from database.models.bracket import Bracket, Match
from database.models.guild import GuildSettings
from database.models.participant import Registration, Team, TeamInvitation
from database.models.tournament import Tournament
from bot.components.state import RegistrationDraft, TournamentWizardDraft


def _colour(value: int | None) -> disnake.Colour:
    return disnake.Colour(value if value is not None else DEFAULT_ACCENT_COLOR)


def _sep(large: bool = False) -> ui.Separator:
    return ui.Separator(
        divider=True,
        spacing=disnake.SeparatorSpacing.large if large else disnake.SeparatorSpacing.small,
    )


def _format_prize_pool(prize_pool: str | None) -> str:
    text = (prize_pool or "—").replace("\\n", "\n").strip()
    if "\n" in text:
        return f"**Призовой фонд:**\n{text}"
    return f"**Призовой фонд:** {text}"


def build_notice_container(
    title: str,
    body: str,
    *,
    color: int = DEFAULT_ACCENT_COLOR,
) -> list[ui.Container]:

    return [
        ui.Container(
            ui.TextDisplay(f"### {title}\n{body}"),
            accent_colour=_colour(color),
        )
    ]


def build_admin_menu_container(guild_name: str) -> list[ui.Container]:

    return [
        ui.Container(
            ui.TextDisplay(
                f"## Панель управления турнирами\n"
                f"Сервер: **{guild_name}**\n"
                f"Выберите раздел для работы с турнирами и настройками системы."
            ),
            _sep(),
            ui.ActionRow(
                ui.Button(
                    label="Создать турнир",
                    style=disnake.ButtonStyle.primary,
                    custom_id="tb:menu:create",
                ),
                ui.Button(
                    label="Список турниров",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:menu:list:1",
                ),
                ui.Button(
                    label="Настройки",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:menu:settings",
                ),
            ),
            accent_colour=_colour(DEFAULT_ACCENT_COLOR),
        )
    ]


def _wizard_preview_blocks(draft: TournamentWizardDraft) -> list:
    blocks: list = []
    if draft.top_image_url:
        blocks.append(ui.MediaGallery(disnake.MediaGalleryItem(draft.top_image_url)))

    header_text = f"## {draft.name or 'Новый турнир'}\n{draft.description or '—'}"
    if draft.thumbnail_url:
        blocks.append(
            ui.Section(
                ui.TextDisplay(header_text),
                accessory=ui.Thumbnail(draft.thumbnail_url),
            )
        )
    else:
        blocks.append(ui.TextDisplay(header_text))

    blocks.append(_sep())
    type_str = (
        f"{TOURNAMENT_TYPE_LABELS[draft.tournament_type]}"
        + (f" ({draft.team_size} игр.)" if draft.tournament_type == TournamentType.GROUP else "")
        if draft.tournament_type
        else "Не выбран"
    )
    fmt_str = MATCH_FORMAT_LABELS[draft.match_format] if draft.match_format else "Не выбран"
    brk_str = BRACKET_TYPE_LABELS[draft.bracket_type] if draft.bracket_type else "Не выбрана"

    blocks.append(
        ui.TextDisplay(
            f"{_format_prize_pool(draft.prize_pool)}\n"
            f"**Тип турнира:** {type_str}\n"
            f"**Формат матчей:** {fmt_str}\n"
            f"**Сетка:** {brk_str}\n"
            f"**Количество победителей:** {draft.winners_count}\n"
            f"**Правила:** {draft.rules[:300] + ('...' if len(draft.rules) > 300 else '') if draft.rules else '—'}"
        )
    )
    if draft.bottom_image_url:
        blocks.append(ui.MediaGallery(disnake.MediaGalleryItem(draft.bottom_image_url)))
    return blocks


def build_wizard_container(draft: TournamentWizardDraft) -> list[ui.Container]:

    items: list = [
        ui.TextDisplay(f"-# Мастер создания турнира — Шаг {draft.step} из 6"),
        *_wizard_preview_blocks(draft),
        _sep(),
    ]

    if draft.step == 2:
        items.append(
            ui.TextDisplay(
                "**Шаг 2. Оформление**\n"
                "Добавьте изображения и цвет оформления или пропустите этот шаг для стандартного стиля."
            )
        )
        items.append(
            ui.ActionRow(
                ui.Button(
                    label="Настроить оформление",
                    style=disnake.ButtonStyle.primary,
                    custom_id="tb:wiz:open_step2",
                ),
                ui.Button(
                    label="Пропустить",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:wiz:skip_step2",
                ),
                ui.Button(
                    label="Назад",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:wiz:back:1",
                ),
            )
        )
    elif draft.step == 3:
        items.append(
            ui.TextDisplay("**Шаг 3. Тип турнира**\nВыберите индивидуальный или командный формат.")
        )
        items.append(
            ui.ActionRow(
                ui.StringSelect(
                    custom_id="tb:wiz:type",
                    placeholder="Выберите тип турнира",
                    options=[
                        disnake.SelectOption(
                            label="Solo — индивидуальный турнир",
                            value=TournamentType.SOLO.value,
                            default=draft.tournament_type == TournamentType.SOLO,
                        ),
                        disnake.SelectOption(
                            label="Group — командный турнир",
                            value=TournamentType.GROUP.value,
                            default=draft.tournament_type == TournamentType.GROUP,
                        ),
                    ],
                )
            )
        )
        items.append(
            ui.ActionRow(
                ui.Button(
                    label="Назад",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:wiz:back:2",
                ),
                ui.Button(
                    label="Отменить",
                    style=disnake.ButtonStyle.danger,
                    custom_id="tb:wiz:cancel",
                ),
            )
        )
    elif draft.step == 4:
        items.append(ui.TextDisplay("**Шаг 4. Формат матчей**\nВыберите серию игр для матчей."))
        items.append(
            ui.ActionRow(
                ui.StringSelect(
                    custom_id="tb:wiz:format",
                    placeholder="Выберите формат матчей",
                    options=[
                        disnake.SelectOption(
                            label=MATCH_FORMAT_LABELS[fmt],
                            value=fmt.value,
                            default=draft.match_format == fmt,
                        )
                        for fmt in MatchFormat
                    ],
                )
            )
        )
        items.append(
            ui.ActionRow(
                ui.Button(
                    label="Назад",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:wiz:back:3",
                ),
                ui.Button(
                    label="Отменить",
                    style=disnake.ButtonStyle.danger,
                    custom_id="tb:wiz:cancel",
                ),
            )
        )
    elif draft.step == 5:
        items.append(
            ui.TextDisplay("**Шаг 5. Тип турнирной сетки**\nВыберите структуру проведения турнира.")
        )
        items.append(
            ui.ActionRow(
                ui.StringSelect(
                    custom_id="tb:wiz:bracket",
                    placeholder="Выберите тип сетки",
                    options=[
                        disnake.SelectOption(
                            label=BRACKET_TYPE_LABELS[bt],
                            value=bt.value,
                            default=draft.bracket_type == bt,
                        )
                        for bt in BracketType
                    ],
                )
            )
        )
        items.append(
            ui.ActionRow(
                ui.Button(
                    label="Назад",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:wiz:back:4",
                ),
                ui.Button(
                    label="Отменить",
                    style=disnake.ButtonStyle.danger,
                    custom_id="tb:wiz:cancel",
                ),
            )
        )
    else:
        items.append(
            ui.TextDisplay(
                "**Шаг 6. Предварительный просмотр**\n"
                "Проверьте все параметры перед сохранением черновика турнира."
            )
        )
        items.append(
            ui.ActionRow(
                ui.Button(
                    label="Назад",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:wiz:back:5",
                ),
                ui.Button(
                    label=f"Победителей: {draft.winners_count}",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:wiz:winners",
                ),
                ui.Button(
                    label="Изменить",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:wiz:back:1",
                ),
                ui.Button(
                    label="Сохранить турнир",
                    style=disnake.ButtonStyle.success,
                    custom_id="tb:wiz:save",
                ),
                ui.Button(
                    label="Отменить",
                    style=disnake.ButtonStyle.danger,
                    custom_id="tb:wiz:cancel",
                ),
            )
        )

    return [ui.Container(*items, accent_colour=_colour(draft.embed_color))]


def build_tournament_list_container(
    tournaments: list[tuple[Tournament, int]],
    *,
    page: int,
    page_size: int,
    total: int,
) -> list[ui.Container]:

    total_pages = max(1, math.ceil(total / max(1, page_size)))
    items: list = [
        ui.TextDisplay(
            f"## Список турниров\nСтраница **{page}** из **{total_pages}** · Всего: **{total}**"
        ),
        _sep(),
    ]

    if not tournaments:
        items.append(ui.TextDisplay("Турниров пока нет. Создайте первый турнир из главного меню."))
    else:
        for t, count in tournaments:
            unit = "команд" if t.tournament_type == TournamentType.GROUP else "участников"
            created_tag = to_discord_timestamp(t.created_at, "d")
            status_label = STATUS_LABELS.get(t.status, t.status.value)
            items.append(
                ui.Section(
                    ui.TextDisplay(
                        f"**{t.name}** (`{t.public_code}`)\n"
                        f"-# Создан: {created_tag} · Автор: <@{t.author_id}> · "
                        f"Статус: **{status_label}** · Заявок ({unit}): **{count}**"
                    ),
                    accessory=ui.Button(
                        label="Настройки",
                        style=disnake.ButtonStyle.secondary,
                        custom_id=f"tb:tourn:open:{t.id}",
                    ),
                )
            )
            items.append(_sep())

    items.append(
        ui.ActionRow(
            ui.Button(
                label="Назад",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:menu:list:{max(1, page - 1)}:prev",
                disabled=page <= 1,
            ),
            ui.Button(
                label=f"{page} / {total_pages}",
                style=disnake.ButtonStyle.secondary,
                custom_id="tb:noop:page",
                disabled=True,
            ),
            ui.Button(
                label="Вперёд",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:menu:list:{min(total_pages, page + 1)}:next",
                disabled=page >= total_pages,
            ),
            ui.Button(
                label="Главное меню",
                style=disnake.ButtonStyle.primary,
                custom_id="tb:menu:home",
            ),
        )
    )
    return [ui.Container(*items, accent_colour=_colour(DEFAULT_ACCENT_COLOR))]


def build_tournament_detail_container(
    t: Tournament,
    *,
    reg_count: int,
) -> list[ui.Container]:

    items: list = []
    if t.top_image_url:
        items.append(ui.MediaGallery(disnake.MediaGalleryItem(t.top_image_url)))

    header = f"## {t.name}\n-# ID: `{t.public_code}` · Статус: **{STATUS_LABELS[t.status]}**"
    if t.thumbnail_url:
        items.append(ui.Section(ui.TextDisplay(header), accessory=ui.Thumbnail(t.thumbnail_url)))
    else:
        items.append(ui.TextDisplay(header))

    items.append(_sep())
    unit = "команд" if t.tournament_type == TournamentType.GROUP else "участников"
    type_str = TOURNAMENT_TYPE_LABELS[t.tournament_type] + (
        f" ({t.team_size} игр.)" if t.tournament_type == TournamentType.GROUP else ""
    )
    winners_cnt = t.settings.winners_count if t.settings else 1
    items.append(
        ui.TextDisplay(
            f"{t.description}\n\n"
            f"{_format_prize_pool(t.prize_pool)}\n"
            f"**Тип:** {type_str} · **Формат:** {MATCH_FORMAT_LABELS[t.match_format]} · "
            f"**Сетка:** {BRACKET_TYPE_LABELS[t.bracket_type]}\n"
            f"**Призовых мест:** {winners_cnt}\n"
            f"**Окончание регистрации:** {format_time_pair(t.registration_end_at)}\n"
            f"**Начало турнира:** {format_time_pair(t.start_at)}\n"
            f"**Зарегистрировано ({unit}):** {reg_count}"
        )
    )
    if t.bottom_image_url:
        items.append(ui.MediaGallery(disnake.MediaGalleryItem(t.bottom_image_url)))

    items.append(_sep())
    locked = t.status in LOCKED_STRUCTURE_STATUSES


    items.append(
        ui.ActionRow(
            ui.Button(
                label="Основное",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:tourn:edit_basic:{t.id}",
            ),
            ui.Button(
                label="Оформление",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:tourn:edit_media:{t.id}",
            ),
            ui.Button(
                label="Параметры",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:tourn:edit_cfg:{t.id}",
            ),
            ui.Button(
                label="Заявки",
                style=disnake.ButtonStyle.primary,
                custom_id=f"tb:tourn:apps:{t.id}:1",
            ),
            ui.Button(
                label="Матчи",
                style=disnake.ButtonStyle.primary,
                custom_id=f"tb:tourn:matches:{t.id}:1",
            ),
        )
    )


    can_open_reg = t.status in {
        TournamentStatus.DRAFT,
        TournamentStatus.REGISTRATION_SCHEDULED,
        TournamentStatus.REGISTRATION_CLOSED,
        TournamentStatus.READY,
    }
    can_close_reg = t.status == TournamentStatus.REGISTRATION_OPEN
    can_start = t.status in {
        TournamentStatus.REGISTRATION_OPEN,
        TournamentStatus.REGISTRATION_CLOSED,
        TournamentStatus.READY,
    }
    can_complete = t.status == TournamentStatus.IN_PROGRESS
    can_cancel = t.status not in {TournamentStatus.COMPLETED, TournamentStatus.CANCELLED}

    items.append(
        ui.ActionRow(
            ui.Button(
                label="Начать приём заявок",
                style=disnake.ButtonStyle.success,
                custom_id=f"tb:tourn:open_reg:{t.id}",
                disabled=not can_open_reg,
            ),
            ui.Button(
                label="Закрыть приём",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:tourn:close_reg:{t.id}",
                disabled=not can_close_reg,
            ),
            ui.Button(
                label="Начать турнир",
                style=disnake.ButtonStyle.success,
                custom_id=f"tb:tourn:start:{t.id}",
                disabled=not can_start,
            ),
            ui.Button(
                label="Завершить",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:tourn:complete:{t.id}",
                disabled=not can_complete,
            ),
        )
    )


    items.append(
        ui.ActionRow(
            ui.Button(
                label="Google Таблица",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:tourn:sheets_setup:{t.id}",
            ),
            ui.Button(
                label="Синхронизировать",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:tourn:sync:{t.id}",
            ),
            ui.Button(
                label="Отменить турнир",
                style=disnake.ButtonStyle.danger,
                custom_id=f"tb:tourn:cancel:{t.id}",
                disabled=not can_cancel,
            ),
            ui.Button(
                label="Удалить",
                style=disnake.ButtonStyle.danger,
                custom_id=f"tb:tourn:delete_ask:{t.id}",
            ),
            ui.Button(
                label="К списку",
                style=disnake.ButtonStyle.secondary,
                custom_id="tb:menu:list:1",
            ),
        )
    )
    return [ui.Container(*items, accent_colour=_colour(t.embed_color))]


def build_tournament_sheets_setup_container(
    t: Tournament,
    *,
    service_account_email: str | None,
    just_created: bool = False,
) -> list[ui.Container]:

    email_block = (
        f"`{service_account_email}`"
        if service_account_email
        else "Service Account не настроен в `.env`"
    )
    current_sid = t.settings.google_spreadsheet_id if t.settings else None
    current_line = (
        f"**Текущая таблица:** https://docs.google.com/spreadsheets/d/{current_sid}/edit"
        if current_sid
        else "**Текущая таблица:** не привязана"
    )
    title = (
        f"## Турнир «{t.name}» создан — подключите Google Таблицу"
        if just_created
        else f"## Google Таблица — {t.name}"
    )

    return [
        ui.Container(
            ui.TextDisplay(
                f"{title}\n"
                f"-# ID турнира: `{t.public_code}`\n\n"
                "**Шаг 1.** Откройте вашу Google Таблицу → **Настройки доступа (Share)** и добавьте эту почту с правами **Редактор (Editor)**:\n"
                f"{email_block}\n\n"
                "**Шаг 2.** Нажмите кнопку ниже и вставьте ссылку на Google Таблицу. "
                "Бот сам извлечёт ID, привяжет таблицу к турниру, создаст и оформит листы "
                "`Applications`, `Participants` и `Bracket`.\n\n"
                f"{current_line}"
            ),
            _sep(),
            ui.ActionRow(
                ui.Button(
                    label="Вставить ссылку на таблицу",
                    style=disnake.ButtonStyle.primary,
                    custom_id=f"tb:tourn:sheets_modal:{t.id}",
                ),
                ui.Button(
                    label="Перейти к турниру",
                    style=disnake.ButtonStyle.secondary,
                    custom_id=f"tb:tourn:open:{t.id}",
                ),
            ),
            accent_colour=_colour(t.embed_color),
        )
    ]


def build_public_tournament_container(
    t: Tournament,
    *,
    reg_count: int,
    winners: list[tuple[int, str]] | None = None,
) -> list[ui.Container]:

    items: list = []
    if t.top_image_url:
        items.append(ui.MediaGallery(disnake.MediaGalleryItem(t.top_image_url)))

    title_block = f"# {t.name}\n{t.description}"
    if t.thumbnail_url:
        items.append(
            ui.Section(ui.TextDisplay(title_block), accessory=ui.Thumbnail(t.thumbnail_url))
        )
    else:
        items.append(ui.TextDisplay(title_block))

    items.append(_sep())
    unit = "команд" if t.tournament_type == TournamentType.GROUP else "участников"
    type_str = TOURNAMENT_TYPE_LABELS[t.tournament_type] + (
        f" ({t.team_size} игр.)" if t.tournament_type == TournamentType.GROUP else ""
    )

    if t.status == TournamentStatus.REGISTRATION_CLOSED and t.registration_end_at:
        reg_line = f"Приём заявок завершился {to_discord_timestamp(t.registration_end_at, 'R')}"
    else:
        reg_line = f"Окончание регистрации: {format_time_pair(t.registration_end_at)}"

    winners_cnt = t.settings.winners_count if t.settings else 1
    items.append(
        ui.TextDisplay(
            f"{_format_prize_pool(t.prize_pool)}\n"
            f"**Тип турнира:** {type_str}\n"
            f"**Формат матчей:** {MATCH_FORMAT_LABELS[t.match_format]}\n"
            f"**Тип сетки:** {BRACKET_TYPE_LABELS[t.bracket_type]}\n"
            f"**Призовых мест:** {winners_cnt}\n"
            f"**{reg_line}**\n"
            f"**Начало турнира:** {format_time_pair(t.start_at)}\n"
            f"**Статус:** {STATUS_LABELS[t.status]}"
        )
    )

    if winners:
        items.append(_sep())
        winner_lines = "\n".join(f"**{place} место** — {name}" for place, name in winners)
        items.append(ui.TextDisplay(f"### Победители\n{winner_lines}"))

    if t.bottom_image_url:
        items.append(ui.MediaGallery(disnake.MediaGalleryItem(t.bottom_image_url)))

    items.append(_sep())
    join_disabled = t.status != TournamentStatus.REGISTRATION_OPEN
    items.append(
        ui.ActionRow(
            ui.Button(
                label="Участвовать",
                style=disnake.ButtonStyle.primary,
                custom_id=f"tb:pub:join:{t.id}",
                disabled=join_disabled,
            ),
            ui.Button(
                label="Правила",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:pub:rules:{t.id}",
            ),
            ui.Button(
                label="Сетка",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:pub:bracket:{t.id}",
            ),
        )
    )
    items.append(ui.TextDisplay(f"-# Зарегистрировано ({unit}): {reg_count}"))
    return [ui.Container(*items, accent_colour=_colour(t.embed_color))]


def build_reg_step2_container(draft: RegistrationDraft, tournament_name: str) -> list[ui.Container]:

    agreed_str = "Подтверждено" if draft.agreed_to_rules else "Не подтверждено"
    team_line = f"**Команда:** {draft.team_name}\n" if draft.team_name else ""
    return [
        ui.Container(
            ui.TextDisplay(
                f"## Подтверждение заявки — {tournament_name}\n"
                f"{team_line}"
                f"**Имя:** {draft.full_name}\n"
                f"**Возраст:** {draft.age}\n"
                f"**Игровой ник:** {draft.game_nick}\n"
                f"**Часовой пояс:** {draft.timezone_str}\n"
                f"**Профиль:** {draft.profile_url}\n"
                f"**Ранг / MMR / ELO:** {draft.rank_mmr or 'Не указан'}\n"
                f"**Согласие с правилами:** {agreed_str}"
            ),
            _sep(),
            ui.ActionRow(
                ui.Button(
                    label="Указать ранг и профиль"
                    if not draft.rank_mmr
                    else "Изменить ранг/профиль",
                    style=disnake.ButtonStyle.secondary,
                    custom_id=f"tb:reg:open_part2:{draft.tournament_id}",
                ),
                ui.Button(
                    label="[✓] Согласен с правилами"
                    if draft.agreed_to_rules
                    else "[ ] Согласиться с правилами",
                    style=(
                        disnake.ButtonStyle.success
                        if draft.agreed_to_rules
                        else disnake.ButtonStyle.secondary
                    ),
                    custom_id=f"tb:reg:toggle_rules:{draft.tournament_id}",
                ),
                ui.Button(
                    label="Отправить заявку",
                    style=disnake.ButtonStyle.primary,
                    custom_id=f"tb:reg:confirm:{draft.tournament_id}",
                    disabled=not (draft.agreed_to_rules and draft.rank_mmr and draft.profile_url),
                ),
            ),
            accent_colour=_colour(DEFAULT_ACCENT_COLOR),
        )
    ]


def build_team_dashboard_container(
    team: Team,
    tournament: Tournament,
    *,
    pending_invites: list[TeamInvitation],
) -> list[ui.Container]:

    subs = tournament.substitutes_count or 0
    total_cap = team.max_members + subs
    is_full = len(team.members) >= total_cap
    cap_label = f"{team.max_members} осн. + {subs} зап." if subs > 0 else f"{team.max_members}"
    fill_status = (
        "Укомплектована" if is_full else f"Набор открыт ({len(team.members)}/{total_cap})"
    )

    def _member_line(idx: int, m) -> str:
        role_base = "Капитан" if m.is_captain else ("Запасной" if m.is_substitute else "Участник")
        tag_part = f" · `{m.role_tag}`" if m.role_tag else ""
        return f"{idx}. **{m.game_nick}** (<@{m.user_id}>) — {role_base}{tag_part} · {m.rank_mmr}"

    roster_lines = [_member_line(idx, m) for idx, m in enumerate(team.members, start=1)]
    inv_lines = [
        f"• <@{inv.invitee_user_id}> (истекает {to_discord_timestamp(inv.expires_at, 'R')})"
        for inv in pending_invites
    ]

    header_text = (
        f"## Команда «{team.name}»\n"
        f"-# Турнир: **{tournament.name}**\n\n"
        f"**Капитан:** <@{team.captain_user_id}>\n"
        f"**Участники:** {len(team.members)} / {total_cap} ({cap_label})\n"
        f"**Статус заполнения:** {fill_status}"
    )

    body = "**Состав:**\n" + ("\n".join(roster_lines) if roster_lines else "—")
    if inv_lines:
        body += "\n\n**Ожидающие приглашения:**\n" + "\n".join(inv_lines)

    allow_leave = tournament.settings.allow_team_leave if tournament.settings else True
    reg_open = tournament.status == TournamentStatus.REGISTRATION_OPEN
    has_kickable = len(team.members) > 1

    items: list = []
    if team.avatar_url:
        items.append(ui.Section(ui.TextDisplay(header_text), accessory=ui.Thumbnail(team.avatar_url)))
    else:
        items.append(ui.TextDisplay(header_text))
    items.append(ui.TextDisplay(body))
    items.append(_sep())
    items.append(
        ui.ActionRow(
            ui.Button(
                label="Пригласить в команду",
                style=disnake.ButtonStyle.primary,
                custom_id=f"tb:team:invite_pick:{team.id}",
                disabled=is_full or not reg_open,
            ),
            ui.Button(
                label="Обновить состав",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:team:view:{team.id}",
            ),
            ui.Button(
                label="Отменить приглашение",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:team:cancel_inv_pick:{team.id}",
                disabled=not pending_invites,
            ),
            ui.Button(
                label="Покинуть команду",
                style=disnake.ButtonStyle.danger,
                custom_id=f"tb:team:leave:{team.id}",
                disabled=not allow_leave,
            ),
        )
    )
    items.append(
        ui.ActionRow(
            ui.Button(
                label="Тег игрока",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:team:tag_pick:{team.id}",
            ),
            ui.Button(
                label="Аватар команды",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:team:avatar_modal:{team.id}",
            ),
            ui.Button(
                label="Кикнуть игрока",
                style=disnake.ButtonStyle.danger,
                custom_id=f"tb:team:kick_pick:{team.id}",
                disabled=not has_kickable,
            ),
        )
    )
    return [ui.Container(*items, accent_colour=_colour(tournament.embed_color))]


def build_field_rejection_dm_container(
    *,
    tournament_name: str,
    guild_name: str,
    guild_id: int,
    reg_id: int,
    field_key: str,
    field_label: str,
    reason: str | None = None,
) -> list[ui.Container]:

    reason_block = f"\n**Причина:** {reason}\n" if reason else "\n"
    return [
        ui.Container(
            ui.TextDisplay(
                f"## Требуется исправление заявки\n"
                f"Организатор турнира **«{tournament_name}»** с сервера "
                f"[{guild_name}](https://discord.com/channels/{guild_id}) "
                f"отклонил пункт **«{field_label}»**.{reason_block}"
                "Измените пункт по кнопке ниже. После исправления заявка команды будет "
                "автоматически подана повторно."
            ),
            _sep(),
            ui.ActionRow(
                ui.Button(
                    label="Исправить",
                    style=disnake.ButtonStyle.primary,
                    custom_id=f"tb:fix:open:{reg_id}:{field_key}",
                ),
            ),
            accent_colour=_colour(0xEAB308),
        )
    ]


def build_dm_invitation_container(
    invitation: TeamInvitation,
    *,
    tournament_name: str,
    team_name: str,
) -> list[ui.Container]:

    return [
        ui.Container(
            ui.TextDisplay(
                f"## Приглашение в команду\n"
                f"<@{invitation.inviter_user_id}> пригласил вас в команду **«{team_name}»** "
                f"турнира **«{tournament_name}»**.\n\n"
                f"При принятии заявки вы будете участвовать от имени этой команды.\n"
                f"При отказе вы не будете участвовать от имени этой команды.\n"
                f"-# Приглашение действительно до {to_discord_timestamp(invitation.expires_at, 'F')}"
            ),
            _sep(),
            ui.ActionRow(
                ui.Button(
                    label="Принять",
                    style=disnake.ButtonStyle.success,
                    custom_id=f"tb:inv:accept:{invitation.id}",
                ),
                ui.Button(
                    label="Отказать",
                    style=disnake.ButtonStyle.danger,
                    custom_id=f"tb:inv:decline:{invitation.id}",
                ),
            ),
            accent_colour=_colour(DEFAULT_ACCENT_COLOR),
        )
    ]


def build_applications_list_container(
    tournament: Tournament,
    registrations: list[Registration],
    *,
    page: int = 1,
    page_size: int = 5,
) -> list[ui.Container]:

    total = len(registrations)
    total_pages = max(1, math.ceil(total / max(1, page_size)))
    page = max(1, min(page, total_pages))
    slice_items = registrations[(page - 1) * page_size : page * page_size]

    items: list = [
        ui.TextDisplay(
            f"## Заявки — {tournament.name}\n"
            f"Страница **{page}** из **{total_pages}** · Всего заявок: **{total}**"
        ),
        _sep(),
    ]

    if not slice_items:
        items.append(ui.TextDisplay("Заявок пока нет."))
    else:
        for reg in slice_items:
            title = f"Команда «{reg.team.name}»" if reg.team else reg.game_nick
            status_lbl = REGISTRATION_STATUS_LABELS.get(reg.status, reg.status.value)
            items.append(
                ui.Section(
                    ui.TextDisplay(
                        f"**#{reg.id} · {title}** (<@{reg.user_id}>)\n"
                        f"-# Возраст: {reg.age} · Ранг: {reg.rank_mmr} · Статус: **{status_lbl}**"
                    ),
                    accessory=ui.Button(
                        label="Подробнее",
                        style=disnake.ButtonStyle.secondary,
                        custom_id=f"tb:app:view:{reg.id}",
                    ),
                )
            )
            items.append(_sep())

    items.append(
        ui.ActionRow(
            ui.Button(
                label="Назад",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:tourn:apps:{tournament.id}:{max(1, page - 1)}:prev",
                disabled=page <= 1,
            ),
            ui.Button(
                label="Вперёд",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:tourn:apps:{tournament.id}:{min(total_pages, page + 1)}:next",
                disabled=page >= total_pages,
            ),
            ui.Button(
                label="К турниру",
                style=disnake.ButtonStyle.primary,
                custom_id=f"tb:tourn:open:{tournament.id}",
            ),
        )
    )
    return [ui.Container(*items, accent_colour=_colour(tournament.embed_color))]


def build_application_detail_container(reg: Registration) -> list[ui.Container]:

    status_lbl = REGISTRATION_STATUS_LABELS.get(reg.status, reg.status.value)
    team_info = ""
    if reg.team:
        members_str = "\n".join(
            f"  • {m.game_nick} (<@{m.user_id}>, {m.age} лет, {m.rank_mmr})"
            for m in reg.team.members
        )
        team_info = f"\n**Команда:** {reg.team.name}\n**Состав:**\n{members_str}"

    return [
        ui.Container(
            ui.TextDisplay(
                f"## Заявка #{reg.id}\n"
                f"**Пользователь:** <@{reg.user_id}> (`{reg.username}`)\n"
                f"**Имя:** {reg.full_name} · **Возраст:** {reg.age}\n"
                f"**Игровой ник:** {reg.game_nick}\n"
                f"**Часовой пояс:** {reg.timezone}\n"
                f"**Профиль:** {reg.profile_url}\n"
                f"**Ранг / MMR / ELO:** {reg.rank_mmr}\n"
                f"**Статус:** {status_lbl}\n"
                f"**Подана:** {to_discord_timestamp(reg.created_at, 'F')}"
                f"{team_info}"
            ),
            _sep(),
            ui.ActionRow(
                ui.Button(
                    label="Принять",
                    style=disnake.ButtonStyle.success,
                    custom_id=f"tb:app:accept:{reg.id}",
                ),
                ui.Button(
                    label="Отклонить",
                    style=disnake.ButtonStyle.danger,
                    custom_id=f"tb:app:reject:{reg.id}",
                ),
                ui.Button(
                    label="Дисквалифицировать",
                    style=disnake.ButtonStyle.danger,
                    custom_id=f"tb:app:dq:{reg.id}",
                ),
                ui.Button(
                    label="Восстановить",
                    style=disnake.ButtonStyle.secondary,
                    custom_id=f"tb:app:restore:{reg.id}",
                ),
            ),
            ui.ActionRow(
                ui.Button(
                    label="Изменить данные",
                    style=disnake.ButtonStyle.secondary,
                    custom_id=f"tb:app:edit:{reg.id}",
                ),
                ui.Button(
                    label="К списку заявок",
                    style=disnake.ButtonStyle.primary,
                    custom_id=f"tb:tourn:apps:{reg.tournament_id}:1",
                ),
            ),
            accent_colour=_colour(DEFAULT_ACCENT_COLOR),
        )
    ]


def build_bracket_view_container(
    tournament: Tournament,
    bracket: Bracket | None,
) -> list[ui.Container]:

    if bracket is None or not bracket.rounds:
        return build_notice_container(
            f"Сетка — {tournament.name}",
            "Турнирная сетка ещё не сформирована. Она появится после старта турнира.",
            color=tournament.embed_color,
        )

    lines: list[str] = [f"## Сетка турнира — {tournament.name}"]
    for rnd in bracket.rounds:
        lines.append(f"\n**{rnd.name}**")
        for bm in rnd.bracket_matches:
            m = bm.match
            p1 = m.participant1.display_name if m.participant1 else ("BYE" if m.is_bye else "TBD")
            p2 = m.participant2.display_name if m.participant2 else ("BYE" if m.is_bye else "TBD")
            score = f"`{m.score_p1}:{m.score_p2}`" if not m.is_bye else "`BYE`"
            status = MATCH_STATUS_LABELS.get(m.status, m.status.value)
            lines.append(f"M{m.match_number} · {p1} {score} {p2} — *{status}*")

    content = "\n".join(lines)
    if len(content) > 3800:
        content = content[:3750] + "\n... (полная сетка доступна в Google Sheets)"

    return [
        ui.Container(
            ui.TextDisplay(content),
            accent_colour=_colour(tournament.embed_color),
        )
    ]


def build_matches_list_container(
    tournament: Tournament,
    matches: list[Match],
    *,
    page: int = 1,
    page_size: int = 5,
) -> list[ui.Container]:

    playable = [m for m in matches if not m.is_bye]
    total = len(playable)
    total_pages = max(1, math.ceil(total / max(1, page_size)))
    page = max(1, min(page, total_pages))
    slice_items = playable[(page - 1) * page_size : page * page_size]

    items: list = [
        ui.TextDisplay(
            f"## Матчи — {tournament.name}\n"
            f"Страница **{page}** из **{total_pages}** · Всего матчей: **{total}**"
        ),
        _sep(),
    ]

    if not slice_items:
        items.append(ui.TextDisplay("Матчи ещё не созданы. Запустите турнир для генерации сетки."))
    else:
        for m in slice_items:
            p1 = m.participant1.display_name if m.participant1 else "TBD"
            p2 = m.participant2.display_name if m.participant2 else "TBD"
            status_lbl = MATCH_STATUS_LABELS.get(m.status, m.status.value)
            pause_str = " (ПАУЗА)" if m.is_paused else ""
            items.append(
                ui.Section(
                    ui.TextDisplay(
                        f"**M{m.match_number} · {p1} vs {p2}** (`{m.score_p1}:{m.score_p2}`)\n"
                        f"-# Раунд {m.round_number} ({m.section.value}) · Статус: **{status_lbl}{pause_str}**"
                    ),
                    accessory=ui.Button(
                        label="Управлять",
                        style=disnake.ButtonStyle.secondary,
                        custom_id=f"tb:match:view:{m.id}",
                    ),
                )
            )
            items.append(_sep())

    items.append(
        ui.ActionRow(
            ui.Button(
                label="Назад",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:tourn:matches:{tournament.id}:{max(1, page - 1)}:prev",
                disabled=page <= 1,
            ),
            ui.Button(
                label="Вперёд",
                style=disnake.ButtonStyle.secondary,
                custom_id=f"tb:tourn:matches:{tournament.id}:{min(total_pages, page + 1)}:next",
                disabled=page >= total_pages,
            ),
            ui.Button(
                label="К турниру",
                style=disnake.ButtonStyle.primary,
                custom_id=f"tb:tourn:open:{tournament.id}",
            ),
        )
    )
    return [ui.Container(*items, accent_colour=_colour(tournament.embed_color))]


def build_match_detail_container(match: Match) -> list[ui.Container]:

    p1 = match.participant1.display_name if match.participant1 else "TBD"
    p2 = match.participant2.display_name if match.participant2 else "TBD"
    winner = match.winner.display_name if match.winner else "—"
    status_lbl = MATCH_STATUS_LABELS.get(match.status, match.status.value)

    return [
        ui.Container(
            ui.TextDisplay(
                f"## Матч M{match.match_number}\n"
                f"**Участник 1:** {p1}\n"
                f"**Участник 2:** {p2}\n"
                f"**Счёт:** `{match.score_p1} : {match.score_p2}`\n"
                f"**Победитель:** {winner}\n"
                f"**Статус:** {status_lbl}" + (" (На паузе)" if match.is_paused else "") + "\n"
                f"**Запланирован:** {format_time_pair(match.scheduled_at)}\n"
                f"**Примечания:** {match.notes or '—'}"
            ),
            _sep(),
            ui.ActionRow(
                ui.Button(
                    label="Начать матч",
                    style=disnake.ButtonStyle.primary,
                    custom_id=f"tb:match:start:{match.id}",
                ),
                ui.Button(
                    label="Указать / изменить счёт",
                    style=disnake.ButtonStyle.success,
                    custom_id=f"tb:match:result:{match.id}",
                ),
                ui.Button(
                    label="Снять паузу" if match.is_paused else "Пауза",
                    style=disnake.ButtonStyle.secondary,
                    custom_id=f"tb:match:pause:{match.id}",
                ),
            ),
            ui.ActionRow(
                ui.Button(
                    label="Перенести",
                    style=disnake.ButtonStyle.secondary,
                    custom_id=f"tb:match:reschedule:{match.id}",
                ),
                ui.Button(
                    label="Спорный результат",
                    style=disnake.ButtonStyle.danger,
                    custom_id=f"tb:match:dispute:{match.id}",
                ),
                ui.Button(
                    label="К матчам",
                    style=disnake.ButtonStyle.secondary,
                    custom_id=f"tb:tourn:matches:{match.tournament_id}:1",
                ),
            ),
            accent_colour=_colour(DEFAULT_ACCENT_COLOR),
        )
    ]


def build_guild_settings_container(
    gs: GuildSettings,
    *,
    bot_default_sa_email: str | None = None,
    bot_default_sheet_id: str | None = None,
    is_guild_owner: bool = False,
) -> list[ui.Container]:

    log_ch = f"<#{gs.log_channel_id}>" if gs.log_channel_id else "Не задан"
    if gs.google_spreadsheet_id:
        sheet_line = f"`{gs.google_spreadsheet_id}` (своя таблица сервера)"
    elif bot_default_sheet_id:
        sheet_line = f"`{bot_default_sheet_id}` (таблица бота по умолчанию)"
    else:
        sheet_line = "Не задана"

    if gs.google_service_account_email:
        sa_line = f"`{gs.google_service_account_email}` (свой ключ сервера)"
    elif bot_default_sa_email:
        sa_line = f"`{bot_default_sa_email}` (ключ бота по умолчанию)"
    else:
        sa_line = "Не настроен"

    access_labels = {
        "admins": "Администраторы сервера (по умолчанию)",
        "owner_only": "Только владелец сервера",
        "custom_users": f"Владелец + выбранные пользователи ({len(gs.allowed_user_ids or [])})",
    }
    access_line = access_labels.get(gs.access_mode, gs.access_mode)

    row1_buttons = [
        ui.Button(
            label="Основные настройки",
            style=disnake.ButtonStyle.primary,
            custom_id="tb:cfg:edit_general",
        ),
        ui.Button(
            label="Google Sheets и логи",
            style=disnake.ButtonStyle.secondary,
            custom_id="tb:cfg:edit_sheets",
        ),
        ui.Button(
            label="Сбросить свой Google-ключ",
            style=disnake.ButtonStyle.danger,
            custom_id="tb:cfg:reset_sa",
            disabled=not bool(gs.google_service_account_email),
        ),
    ]
    if is_guild_owner:
        row1_buttons.append(
            ui.Button(
                label="Доступ к боту (владелец)",
                style=disnake.ButtonStyle.secondary,
                custom_id="tb:cfg:access",
            )
        )

    return [
        ui.Container(
            ui.TextDisplay(
                "## Настройки сервера\n"
                f"**Доступ к боту:** {access_line}\n"
                f"**Турниров на странице:** {gs.tournaments_per_page}\n"
                f"**Часовой пояс по умолчанию:** `{gs.default_timezone}`\n"
                f"**Канал логирования:** {log_ch}\n"
                f"**Google Таблица:** {sheet_line}\n"
                f"**Ключ Google (Service Account):** {sa_line}\n"
                f"**Срок действия приглашения:** {gs.invitation_expire_hours} ч.\n"
                f"**Формат времени:** `{gs.time_display_format}`\n"
                f"**Уведомления:** {'Вкл' if gs.notifications_enabled else 'Выкл'}\n"
                f"**Приглашения:** {'Вкл' if gs.invitations_enabled else 'Выкл'}\n"
                f"**Выход из команды:** {'Разрешён' if gs.allow_team_leave else 'Запрещён'}\n"
                f"**Автосинхронизация Google Sheets:** {'Вкл' if gs.auto_sync_sheets else 'Выкл'}"
            ),
            _sep(),
            ui.ActionRow(*row1_buttons),
            ui.ActionRow(
                ui.Button(
                    label="Уведомления",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:cfg:toggle:notifications_enabled",
                ),
                ui.Button(
                    label="Приглашения",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:cfg:toggle:invitations_enabled",
                ),
                ui.Button(
                    label="Автосинхр.",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:cfg:toggle:auto_sync_sheets",
                ),
                ui.Button(
                    label="Выход из команды",
                    style=disnake.ButtonStyle.secondary,
                    custom_id="tb:cfg:toggle:allow_team_leave",
                ),
                ui.Button(
                    label="Главное меню",
                    style=disnake.ButtonStyle.primary,
                    custom_id="tb:menu:home",
                ),
            ),
            accent_colour=_colour(DEFAULT_ACCENT_COLOR),
        )
    ]
