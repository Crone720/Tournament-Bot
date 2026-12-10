from __future__ import annotations

import disnake
from disnake import ui


def build_wizard_step1_modal(
    *,
    name: str = "",
    description: str = "",
    rules: str = "",
    prize_pool: str = "",
    custom_id: str = "tb:modal:wiz_step1",
    title: str = "Шаг 1 — Основная информация",
) -> ui.Modal:
    return ui.Modal(
        title=title,
        custom_id=custom_id,
        components=[
            ui.TextInput(
                label="Название турнира",
                custom_id="name",
                style=disnake.TextInputStyle.short,
                max_length=200,
                value=name,
                required=True,
            ),
            ui.TextInput(
                label="Описание",
                custom_id="description",
                style=disnake.TextInputStyle.paragraph,
                max_length=2000,
                value=description,
                required=True,
            ),
            ui.TextInput(
                label="Правила",
                custom_id="rules",
                style=disnake.TextInputStyle.paragraph,
                max_length=2000,
                value=rules,
                required=True,
            ),
            ui.TextInput(
                label="Призовой фонд (можно с \\n или переносом)",
                custom_id="prize_pool",
                style=disnake.TextInputStyle.paragraph,
                max_length=1000,
                value=prize_pool,
                placeholder="1 место — 5000₽\n2 место — 2500₽",
                required=True,
            ),
        ],
    )


def build_wizard_step2_modal(
    *,
    top_image_url: str = "",
    bottom_image_url: str = "",
    thumbnail_url: str = "",
    embed_color: str = "",
    custom_id: str = "tb:modal:wiz_step2",
    title: str = "Шаг 2 — Оформление",
) -> ui.Modal:
    return ui.Modal(
        title=title,
        custom_id=custom_id,
        components=[
            ui.TextInput(
                label="URL изображения сверху (необязательно)",
                custom_id="top_image_url",
                style=disnake.TextInputStyle.short,
                value=top_image_url,
                required=False,
                placeholder="https://example.com/banner-top.png",
            ),
            ui.TextInput(
                label="URL изображения снизу (необязательно)",
                custom_id="bottom_image_url",
                style=disnake.TextInputStyle.short,
                value=bottom_image_url,
                required=False,
                placeholder="https://example.com/banner-bottom.png",
            ),
            ui.TextInput(
                label="URL Thumbnail (необязательно)",
                custom_id="thumbnail_url",
                style=disnake.TextInputStyle.short,
                value=thumbnail_url,
                required=False,
                placeholder="https://example.com/thumb.png",
            ),
            ui.TextInput(
                label="Цвет оформления HEX (необязательно)",
                custom_id="embed_color",
                style=disnake.TextInputStyle.short,
                max_length=10,
                value=embed_color,
                required=False,
                placeholder="#2F3136",
            ),
        ],
    )


def build_team_size_modal(current_size: int = 5, current_subs: int = 0) -> ui.Modal:
    return ui.Modal(
        title="Размер команды и запасные",
        custom_id="tb:modal:wiz_team_size",
        components=[
            ui.TextInput(
                label="Основных игроков в команде (2–20)",
                custom_id="team_size",
                style=disnake.TextInputStyle.short,
                max_length=3,
                value=str(current_size),
                required=True,
            ),
            ui.TextInput(
                label="Количество запасных игроков (0–10)",
                custom_id="substitutes_count",
                style=disnake.TextInputStyle.short,
                max_length=2,
                value=str(current_subs),
                required=False,
            ),
        ],
    )


def build_member_tag_modal(
    team_id: int, target_user_id: int, current_tag: str = ""
) -> ui.Modal:
    return ui.Modal(
        title="Тег / роль игрока",
        custom_id=f"tb:modal:team_tag:{team_id}:{target_user_id}",
        components=[
            ui.TextInput(
                label="Тег игрока (например: Support 4)",
                custom_id="role_tag",
                style=disnake.TextInputStyle.short,
                max_length=64,
                value=current_tag,
                placeholder="Support 4 / Carry / Mid / IGL",
                required=False,
            ),
        ],
    )


def build_team_avatar_modal(team_id: int, current_url: str = "") -> ui.Modal:
    return ui.Modal(
        title="Аватар команды",
        custom_id=f"tb:modal:team_avatar:{team_id}",
        components=[
            ui.TextInput(
                label="Ссылка на аватар (.png/.jpg/.gif)",
                custom_id="avatar_url",
                style=disnake.TextInputStyle.short,
                max_length=500,
                value=current_url,
                placeholder="https://example.com/logo.png",
                required=False,
            ),
            ui.Label(
                text="Или прикрепите файл изображения",
                description="Поддерживаются .png, .jpg, .jpeg, .gif (до 5 МБ).",
                component=ui.FileUpload(
                    custom_id="team_avatar_file",
                    min_values=1,
                    max_values=1,
                    required=False,
                ),
            ),
        ],
    )


def build_field_fix_modal(
    reg_id: int, field_key: str, field_label: str, current_value: str
) -> ui.Modal:
    return ui.Modal(
        title=f"Исправить: {field_label[:30]}",
        custom_id=f"tb:modal:fix_field:{reg_id}:{field_key}",
        components=[
            ui.TextInput(
                label=field_label[:45],
                custom_id="new_value",
                style=disnake.TextInputStyle.short,
                max_length=500,
                value=current_value[:500],
                required=True,
            ),
        ],
    )


def build_access_policy_modal(
    current_mode: str = "admins", allowed_user_ids: list[int] | None = None
) -> ui.Modal:
    ids_str = ", ".join(str(u) for u in (allowed_user_ids or []))
    return ui.Modal(
        title="Доступ к управлению ботом",
        custom_id="tb:modal:cfg_access",
        components=[
            ui.TextInput(
                label="Режим: admins | owner_only | custom_users",
                custom_id="access_mode",
                style=disnake.TextInputStyle.short,
                max_length=20,
                value=current_mode,
                required=True,
            ),
            ui.TextInput(
                label="ID пользователей (для custom_users)",
                custom_id="allowed_user_ids",
                style=disnake.TextInputStyle.paragraph,
                max_length=1000,
                value=ids_str,
                placeholder="123456789012345678, 987654321098765432",
                required=False,
            ),
        ],
    )


def build_open_registration_modal(tournament_id: int) -> ui.Modal:
    return ui.Modal(
        title="Открыть приём заявок",
        custom_id=f"tb:modal:open_reg:{tournament_id}",
        components=[
            ui.TextInput(
                label="Дата окончания приёма заявок",
                custom_id="registration_end",
                style=disnake.TextInputStyle.short,
                placeholder="2d 12h | 25.12 15:00 UTC+3 | <t:1798196400:F>",
                required=True,
            ),
            ui.TextInput(
                label="Дата начала турнира",
                custom_id="start_at",
                style=disnake.TextInputStyle.short,
                placeholder="3d | 26.12 18:00 UTC+3 | <t:1798282800:F>",
                required=True,
            ),
            ui.TextInput(
                label="Discord ID канала для публикации",
                custom_id="channel_id",
                style=disnake.TextInputStyle.short,
                placeholder="123456789012345678",
                required=True,
            ),
        ],
    )


def build_registration_part1_modal(
    *,
    custom_id: str,
    title: str,
    include_team_name: bool = False,
    fixed_team_name: str | None = None,
) -> ui.Modal:

    components: list = [
        ui.TextInput(
            label="Имя",
            custom_id="full_name",
            style=disnake.TextInputStyle.short,
            max_length=128,
            required=True,
        ),
        ui.TextInput(
            label="Возраст",
            custom_id="age",
            style=disnake.TextInputStyle.short,
            max_length=3,
            placeholder="18",
            required=True,
        ),
        ui.TextInput(
            label="Игровой ник",
            custom_id="game_nick",
            style=disnake.TextInputStyle.short,
            max_length=128,
            required=True,
        ),
        ui.TextInput(
            label="Часовой пояс",
            custom_id="timezone",
            style=disnake.TextInputStyle.short,
            max_length=64,
            placeholder="UTC+3 или Europe/Moscow",
            required=True,
        ),
    ]
    if include_team_name:
        components.append(
            ui.TextInput(
                label="Название команды" + (" (только чтение)" if fixed_team_name else ""),
                custom_id="team_name",
                style=disnake.TextInputStyle.short,
                max_length=120,
                value=fixed_team_name or "",
                required=True,
            )
        )
    else:
        components.append(
            ui.TextInput(
                label="Ссылка на игровой профиль / Tracker",
                custom_id="profile_url",
                style=disnake.TextInputStyle.short,
                max_length=500,
                placeholder="https://tracker.gg/...",
                required=True,
            )
        )

    return ui.Modal(title=title, custom_id=custom_id, components=components)


def build_registration_part2_modal(
    *,
    custom_id: str,
    title: str,
    profile_url: str = "",
    rank_mmr: str = "",
    include_rules_checkbox: bool = True,
) -> ui.Modal:

    components: list = [
        ui.TextInput(
            label="Ссылка на игровой профиль / Tracker",
            custom_id="profile_url",
            style=disnake.TextInputStyle.short,
            max_length=500,
            value=profile_url,
            placeholder="https://tracker.gg/...",
            required=True,
        ),
        ui.TextInput(
            label="Ранг / MMR / ELO",
            custom_id="rank_mmr",
            style=disnake.TextInputStyle.short,
            max_length=128,
            value=rank_mmr,
            placeholder="Immortal 2 / 2450 ELO",
            required=True,
        ),
    ]
    if include_rules_checkbox:
        components.append(
            ui.Label(
                text="Согласие с правилами турнира",
                description="Подтвердите, что ознакомились и согласны с правилами.",
                component=ui.Checkbox(custom_id="agreed_to_rules", default=False),
            )
        )
    return ui.Modal(title=title, custom_id=custom_id, components=components)


def build_match_result_modal(match_id: int, p1_name: str, p2_name: str) -> ui.Modal:
    return ui.Modal(
        title=f"Результат матча #{match_id}",
        custom_id=f"tb:modal:match_result:{match_id}",
        components=[
            ui.TextInput(
                label=f"Счёт: {p1_name[:35]}",
                custom_id="score_p1",
                style=disnake.TextInputStyle.short,
                max_length=4,
                required=True,
            ),
            ui.TextInput(
                label=f"Счёт: {p2_name[:35]}",
                custom_id="score_p2",
                style=disnake.TextInputStyle.short,
                max_length=4,
                required=True,
            ),
            ui.TextInput(
                label="Комментарий (необязательно)",
                custom_id="comment",
                style=disnake.TextInputStyle.short,
                max_length=255,
                required=False,
            ),
        ],
    )


def build_match_reschedule_modal(match_id: int) -> ui.Modal:
    return ui.Modal(
        title=f"Перенос матча #{match_id}",
        custom_id=f"tb:modal:match_reschedule:{match_id}",
        components=[
            ui.TextInput(
                label="Новое время матча",
                custom_id="new_time",
                style=disnake.TextInputStyle.short,
                placeholder="2h | 25.12 19:00 UTC+3 | <t:1798196400:F>",
                required=True,
            )
        ],
    )


def build_match_dispute_modal(match_id: int) -> ui.Modal:
    return ui.Modal(
        title=f"Спорный результат — Матч #{match_id}",
        custom_id=f"tb:modal:match_dispute:{match_id}",
        components=[
            ui.TextInput(
                label="Причина спора / заметка судьи",
                custom_id="reason",
                style=disnake.TextInputStyle.paragraph,
                max_length=500,
                required=True,
            )
        ],
    )


def build_guild_general_settings_modal(
    *,
    per_page: int,
    timezone_str: str,
    invite_hours: int,
    time_format: str,
) -> ui.Modal:
    return ui.Modal(
        title="Основные настройки системы",
        custom_id="tb:modal:cfg_general",
        components=[
            ui.TextInput(
                label="Турниров на странице (1–15)",
                custom_id="tournaments_per_page",
                style=disnake.TextInputStyle.short,
                value=str(per_page),
                required=True,
            ),
            ui.TextInput(
                label="Часовой пояс по умолчанию",
                custom_id="default_timezone",
                style=disnake.TextInputStyle.short,
                value=timezone_str,
                required=True,
            ),
            ui.TextInput(
                label="Срок действия приглашения (часов, 1–168)",
                custom_id="invitation_expire_hours",
                style=disnake.TextInputStyle.short,
                value=str(invite_hours),
                required=True,
            ),
            ui.TextInput(
                label="Формат времени Discord (F, f, D, d, R)",
                custom_id="time_display_format",
                style=disnake.TextInputStyle.short,
                value=time_format,
                required=True,
            ),
        ],
    )


def build_guild_sheets_settings_modal(
    *,
    log_channel_id: int | None,
    spreadsheet_id: str | None,
) -> ui.Modal:
    return ui.Modal(
        title="Google Sheets и логирование",
        custom_id="tb:modal:cfg_sheets",
        components=[
            ui.TextInput(
                label="ID канала логирования (пусто — убрать)",
                custom_id="log_channel_id",
                style=disnake.TextInputStyle.short,
                value=str(log_channel_id) if log_channel_id else "",
                required=False,
            ),
            ui.TextInput(
                label="Google Таблица (пусто — дефолт бота)",
                custom_id="google_spreadsheet_id",
                style=disnake.TextInputStyle.short,
                value=spreadsheet_id or "",
                placeholder="https://docs.google.com/spreadsheets/d/.../edit",
                required=False,
            ),
            ui.TextInput(
                label="JSON-ключ Google (вставить текст)",
                custom_id="sa_json_text",
                style=disnake.TextInputStyle.paragraph,
                placeholder='{"type":"service_account","client_email":"...","private_key":"..."}',
                required=False,
            ),
            ui.Label(
                text="Или прикрепить JSON-ключ файлом",
                description="Файл .json из Google Cloud Console (до 64 КБ). Пусто — оставить текущий.",
                component=ui.FileUpload(
                    custom_id="sa_json_file",
                    min_values=1,
                    max_values=1,
                    required=False,
                ),
            ),
        ],
    )


def build_tournament_sheets_modal(tournament_id: int) -> ui.Modal:
    return ui.Modal(
        title="Подключение Google Таблицы",
        custom_id=f"tb:modal:tourn_sheets:{tournament_id}",
        components=[
            ui.TextInput(
                label="Ссылка на Google Таблицу или её ID",
                custom_id="spreadsheet_url",
                style=disnake.TextInputStyle.short,
                placeholder="https://docs.google.com/spreadsheets/d/.../edit",
                required=True,
            ),
        ],
    )


def build_winners_count_modal(*, custom_id: str, current_count: int = 1) -> ui.Modal:
    return ui.Modal(
        title="Количество победителей",
        custom_id=custom_id,
        components=[
            ui.TextInput(
                label="Количество призовых мест (1–16)",
                custom_id="winners_count",
                style=disnake.TextInputStyle.short,
                max_length=2,
                value=str(current_count),
                required=True,
            ),
        ],
    )
