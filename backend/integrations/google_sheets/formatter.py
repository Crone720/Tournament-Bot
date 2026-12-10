from __future__ import annotations

from typing import Any

from core.constants import (
    MATCH_STATUS_LABELS,
    REGISTRATION_STATUS_LABELS,
    BracketSection,
)
from database.models.bracket import Bracket
from database.models.participant import Registration, TournamentParticipant

APPLICATIONS_HEADERS = [
    "ID заявки",
    "Discord Username",
    "Discord ID",
    "Имя",
    "Возраст",
    "Игровой ник",
    "Часовой пояс",
    "Ссылка на профиль",
    "Ранг / MMR / ELO",
    "Название команды",
    "Капитан",
    "Состав команды",
    "Дата подачи (UTC)",
    "Статус",
]

PARTICIPANTS_HEADERS = [
    "ID участника",
    "ID заявки",
    "Посев",
    "Discord Username",
    "Discord ID",
    "Имя",
    "Возраст",
    "Игровой ник",
    "Часовой пояс",
    "Ссылка на профиль",
    "Ранг / MMR / ELO",
    "Название команды",
    "Капитан",
    "Состав команды",
    "Группа",
    "Очки",
    "Статус участия",
]


def _rgb(r: int, g: int, b: int) -> dict[str, float]:
    return {"red": r / 255.0, "green": g / 255.0, "blue": b / 255.0}


BG_CANVAS = _rgb(11, 13, 16)
BG_HEADER = _rgb(17, 22, 31)
BG_SECTION = _rgb(24, 30, 42)
BG_ROW_A = _rgb(18, 21, 26)
BG_ROW_B = _rgb(22, 26, 34)
BG_CARD = _rgb(24, 29, 38)
BG_SCORE = _rgb(31, 38, 51)

BORDER_SUBTLE = _rgb(35, 40, 51)
BORDER_CARD = _rgb(59, 69, 89)
BORDER_LINE = _rgb(71, 85, 105)
BORDER_LINE_WIN = _rgb(59, 130, 246)

TXT_PRIMARY = _rgb(230, 232, 236)
TXT_MUTED = _rgb(139, 146, 160)
TXT_WHITE = _rgb(248, 250, 252)

WIN_BG = _rgb(20, 53, 39)
WIN_TXT = _rgb(110, 231, 183)
GOLD_BG = _rgb(46, 37, 16)
GOLD_TXT = _rgb(253, 224, 71)
GOLD_BORDER = _rgb(202, 138, 4)


def format_age_for_sheet(age: int) -> str:

    return f"{age}*"


def _safe_cell(value: Any) -> Any:

    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        if value != "—":
            return f"'{value}"
    return value


def build_applications_rows(registrations: list[Registration]) -> list[list[Any]]:
    rows: list[list[Any]] = [APPLICATIONS_HEADERS]
    for reg in registrations:
        team_name = reg.team.name if reg.team else "—"
        captain = reg.team.captain_username if reg.team else "—"
        if reg.team and reg.team.members:
            roster = ", ".join(
                f"{m.game_nick} ({m.username}, {format_age_for_sheet(m.age)})"
                for m in reg.team.members
            )
        else:
            roster = "—"

        created_str = reg.created_at.strftime("%Y-%m-%d %H:%M") if reg.created_at else ""
        status_label = REGISTRATION_STATUS_LABELS.get(reg.status, reg.status.value)

        rows.append(
            [
                reg.id,
                _safe_cell(reg.username),
                str(reg.user_id),
                _safe_cell(reg.full_name),
                format_age_for_sheet(reg.age),
                _safe_cell(reg.game_nick),
                _safe_cell(reg.timezone),
                _safe_cell(reg.profile_url),
                _safe_cell(reg.rank_mmr),
                _safe_cell(team_name),
                _safe_cell(captain),
                _safe_cell(roster),
                created_str,
                status_label,
            ]
        )
    return rows


def build_participants_rows(participants: list[TournamentParticipant]) -> list[list[Any]]:
    rows: list[list[Any]] = [PARTICIPANTS_HEADERS]
    for p in participants:
        reg = p.registration
        team_name = p.team.name if p.team else "—"
        captain = p.team.captain_username if p.team else "—"
        if p.team and p.team.members:
            roster = ", ".join(
                f"{m.game_nick} ({m.username}, {format_age_for_sheet(m.age)})"
                for m in p.team.members
            )
        else:
            roster = "—"

        participation_status = "Дисквалифицирован" if p.is_disqualified else "Активен"
        rows.append(
            [
                p.id,
                p.registration_id,
                p.seed if p.seed is not None else "—",
                _safe_cell(reg.username) if reg else "—",
                str(reg.user_id) if reg else "—",
                _safe_cell(reg.full_name) if reg else "—",
                format_age_for_sheet(reg.age) if reg else "—",
                _safe_cell(reg.game_nick if reg else p.display_name),
                _safe_cell(reg.timezone) if reg else "—",
                _safe_cell(reg.profile_url) if reg else "—",
                _safe_cell(reg.rank_mmr) if reg else "—",
                _safe_cell(team_name),
                _safe_cell(captain),
                _safe_cell(roster),
                p.group_label or "—",
                p.points,
                participation_status,
            ]
        )
    return rows


def build_bracket_grid(
    bracket: Bracket | None,
    participants: list[TournamentParticipant],
) -> tuple[list[list[Any]], list[dict[str, Any]]]:

    if bracket is None or not bracket.rounds:
        return [["Турнирная сетка ещё не сформирована"]], []

    p_map = {p.id: p.display_name for p in participants}
    grid: list[list[Any]] = []
    hints: list[dict[str, Any]] = []

    def _p_name(pid: int | None) -> str:
        if pid is None:
            return "TBD"
        return p_map.get(pid, f"#{pid}")


    if bracket.winner_participant_id:
        grid.append(["ЧЕМПИОН ТУРНИРА", _p_name(bracket.winner_participant_id)])
        hints.append({"type": "champion", "row": len(grid) - 1, "col": 0})
        if bracket.runner_up_participant_id:
            grid.append(["2 МЕСТО (ФИНАЛИСТ)", _p_name(bracket.runner_up_participant_id)])
            hints.append({"type": "runner_up", "row": len(grid) - 1, "col": 0})
        grid.append([])


    group_rounds = [r for r in bracket.rounds if r.section == BracketSection.GROUP]
    if group_rounds:
        grid.append(["ГРУППОВОЙ ЭТАП — ТАБЛИЦА И МАТЧИ"])
        hints.append({"type": "section_title", "row": len(grid) - 1, "cols": 6})
        for gr in group_rounds:
            grid.append([gr.name, "Участник", "Победы", "Поражения", "Очки", "Посев"])
            hints.append({"type": "header", "row": len(grid) - 1, "cols": 6})
            grp_players = sorted(
                [p for p in participants if p.group_label == gr.group_label],
                key=lambda x: (-x.points, -x.wins, x.losses, x.seed or 999),
            )
            for idx, gp in enumerate(grp_players, start=1):
                grid.append([idx, gp.display_name, gp.wins, gp.losses, gp.points, gp.seed or "—"])
            grid.append(["Матч #", "Участник 1", "Счёт", "Участник 2", "Победитель", "Статус"])
            hints.append({"type": "sub_header", "row": len(grid) - 1, "cols": 6})
            for bm in gr.bracket_matches:
                m = bm.match
                score_str = f"{m.score_p1} : {m.score_p2}"
                grid.append(
                    [
                        f"M{m.match_number}",
                        _p_name(m.participant1_id),
                        score_str,
                        _p_name(m.participant2_id),
                        _p_name(m.winner_id) if m.winner_id else "—",
                        MATCH_STATUS_LABELS.get(m.status, m.status.value),
                    ]
                )
            grid.append([])


    elim_sections = [
        (BracketSection.WINNERS, "ТУРНИРНАЯ СЕТКА"),
        (BracketSection.PLAYOFFS, "ПЛЕЙ-ОФФ"),
        (BracketSection.LOSERS, "НИЖНЯЯ СЕТКА"),
        (BracketSection.GRAND_FINAL, "ГРАНД-ФИНАЛ"),
    ]

    for sec, sec_title in elim_sections:
        sec_rounds = sorted(
            [r for r in bracket.rounds if r.section == sec],
            key=lambda r: r.round_number,
        )
        if not sec_rounds:
            continue

        total_cols = len(sec_rounds) * 4 - 2
        grid.append([sec_title] + [""] * max(0, total_cols - 1))
        hints.append({"type": "section_title", "row": len(grid) - 1, "cols": total_cols})

        header_row = [""] * total_cols
        for r_idx, rnd in enumerate(sec_rounds):
            col = r_idx * 4
            header_row[col] = rnd.name
            header_row[col + 1] = "Счёт"
        grid.append(header_row)
        hints.append({"type": "header", "row": len(grid) - 1, "cols": total_cols})
        grid.append([""] * total_cols)

        max_matches = max(len(r.bracket_matches) for r in sec_rounds)
        block_height = max_matches * 4
        start_row = len(grid)
        for _ in range(block_height):
            grid.append([""] * total_cols)


        match_centers: dict[int, tuple[int, int, bool]] = {}

        for r_idx, rnd in enumerate(sec_rounds):
            col = r_idx * 4
            matches = rnd.bracket_matches
            step = max(4, block_height // max(1, len(matches)))
            offset = (step - 3) // 2
            for m_idx, bm in enumerate(matches):
                m = bm.match
                base_r = start_row + m_idx * step + max(0, offset)
                if base_r + 2 >= len(grid):
                    while len(grid) <= base_r + 2:
                        grid.append([""] * total_cols)

                p1_label = _p_name(m.participant1_id)
                p2_label = (
                    "BYE"
                    if m.is_bye and m.participant2_id is None
                    else _p_name(m.participant2_id)
                )
                if m.is_bye and m.participant1_id is None:
                    p1_label = "BYE"

                grid[base_r][col] = f"M{m.match_number} · {p1_label}"
                grid[base_r][col + 1] = m.score_p1 if not m.is_bye else "—"
                grid[base_r + 1][col] = f"M{m.match_number} · {p2_label}"
                grid[base_r + 1][col + 1] = m.score_p2 if not m.is_bye else "—"
                grid[base_r + 2][col] = MATCH_STATUS_LABELS.get(m.status, m.status.value)

                hints.append({"type": "match_box", "row": base_r, "col": col})
                hints.append({"type": "match_status", "row": base_r + 2, "col": col})
                if m.winner_id is not None:
                    win_row = base_r if m.winner_id == m.participant1_id else base_r + 1
                    hints.append({"type": "winner", "row": win_row, "col": col})

                match_centers[m.id] = (base_r, col, m.winner_id is not None)


        for rnd in sec_rounds:
            for bm in rnd.bracket_matches:
                m = bm.match
                if bm.next_winner_match_id and bm.next_winner_match_id in match_centers:
                    r_from, col_from, is_done = match_centers[m.id]
                    r_to, col_to, _ = match_centers[bm.next_winner_match_id]
                    if col_to == col_from + 4:
                        hints.append(
                            {
                                "type": "connector",
                                "row_from": r_from,
                                "row_to": r_to,
                                "col_left": col_from + 2,
                                "col_right": col_from + 3,
                                "active": is_done,
                            }
                        )

        grid.append([])

    return grid, hints


def build_table_style_requests(
    sheet_id: int,
    num_rows: int,
    num_cols: int,
    *,
    status_col_index: int | None = None,
) -> list[dict[str, Any]]:

    total_rows = max(40, num_rows + 15)
    requests: list[dict[str, Any]] = [

        {
            "updateSheetProperties": {
                "properties": {
                    "sheetId": sheet_id,
                    "gridProperties": {"frozenRowCount": 1, "hideGridlines": False},
                },
                "fields": "gridProperties.frozenRowCount,gridProperties.hideGridlines",
            }
        },

        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": total_rows,
                    "startColumnIndex": 0,
                    "endColumnIndex": num_cols,
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": BG_CANVAS,
                        "textFormat": {
                            "foregroundColor": TXT_PRIMARY,
                            "fontFamily": "Inter",
                            "fontSize": 10,
                        },
                        "verticalAlignment": "MIDDLE",
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat,verticalAlignment)",
            }
        },

        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": num_cols,
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": BG_HEADER,
                        "textFormat": {
                            "foregroundColor": TXT_WHITE,
                            "bold": True,
                            "fontFamily": "Inter",
                            "fontSize": 10,
                        },
                        "horizontalAlignment": "CENTER",
                        "verticalAlignment": "MIDDLE",
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment)",
            }
        },

        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "ROWS",
                    "startIndex": 0,
                    "endIndex": 1,
                },
                "properties": {"pixelSize": 34},
                "fields": "pixelSize",
            }
        },

        {
            "updateBorders": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": max(1, num_rows),
                    "startColumnIndex": 0,
                    "endColumnIndex": num_cols,
                },
                "top": {"style": "SOLID", "color": BORDER_CARD},
                "bottom": {"style": "SOLID", "color": BORDER_CARD},
                "left": {"style": "SOLID", "color": BORDER_SUBTLE},
                "right": {"style": "SOLID", "color": BORDER_SUBTLE},
                "innerHorizontal": {"style": "SOLID", "color": BORDER_SUBTLE},
                "innerVertical": {"style": "SOLID", "color": BORDER_SUBTLE},
            }
        },

        {
            "setBasicFilter": {
                "filter": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 0,
                        "endRowIndex": max(1, num_rows),
                        "startColumnIndex": 0,
                        "endColumnIndex": num_cols,
                    }
                }
            }
        },

        {
            "autoResizeDimensions": {
                "dimensions": {
                    "sheetId": sheet_id,
                    "dimension": "COLUMNS",
                    "startIndex": 0,
                    "endIndex": num_cols,
                }
            }
        },
    ]


    for row_idx in range(1, num_rows):
        bg = BG_ROW_A if row_idx % 2 == 1 else BG_ROW_B
        requests.append(
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": row_idx,
                        "endRowIndex": row_idx + 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": num_cols,
                    },
                    "cell": {"userEnteredFormat": {"backgroundColor": bg}},
                    "fields": "userEnteredFormat.backgroundColor",
                }
            }
        )


    if status_col_index is not None:
        status_rules = [
            ("Принята", WIN_BG, WIN_TXT),
            ("Активен", WIN_BG, WIN_TXT),
            ("На рассмотрении", _rgb(58, 43, 18), _rgb(252, 211, 77)),
            ("Отклонена", _rgb(59, 22, 27), _rgb(252, 165, 165)),
            ("Дисквалифицирована", _rgb(59, 22, 27), _rgb(252, 165, 165)),
            ("Дисквалифицирован", _rgb(59, 22, 27), _rgb(252, 165, 165)),
        ]
        for idx, (text_val, bg_color, fg_color) in enumerate(status_rules):
            requests.append(
                {
                    "addConditionalFormatRule": {
                        "rule": {
                            "ranges": [
                                {
                                    "sheetId": sheet_id,
                                    "startRowIndex": 1,
                                    "endRowIndex": max(2, num_rows + 50),
                                    "startColumnIndex": status_col_index,
                                    "endColumnIndex": status_col_index + 1,
                                }
                            ],
                            "booleanRule": {
                                "condition": {
                                    "type": "TEXT_EQ",
                                    "values": [{"userEnteredValue": text_val}],
                                },
                                "format": {
                                    "backgroundColor": bg_color,
                                    "textFormat": {"foregroundColor": fg_color, "bold": True},
                                },
                            },
                        },
                        "index": idx,
                    }
                }
            )

    return requests


def build_bracket_style_requests(
    sheet_id: int,
    num_rows: int,
    num_cols: int,
    hints: list[dict[str, Any]],
) -> list[dict[str, Any]]:

    canvas_rows = max(45, num_rows + 10)
    canvas_cols = max(14, num_cols + 2)

    requests: list[dict[str, Any]] = [

        {
            "updateSheetProperties": {
                "properties": {
                    "sheetId": sheet_id,
                    "gridProperties": {"hideGridlines": True},
                },
                "fields": "gridProperties.hideGridlines",
            }
        },

        {
            "updateBorders": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": canvas_rows,
                    "startColumnIndex": 0,
                    "endColumnIndex": canvas_cols,
                },
                "top": {"style": "NONE"},
                "bottom": {"style": "NONE"},
                "left": {"style": "NONE"},
                "right": {"style": "NONE"},
                "innerHorizontal": {"style": "NONE"},
                "innerVertical": {"style": "NONE"},
            }
        },

        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": canvas_rows,
                    "startColumnIndex": 0,
                    "endColumnIndex": canvas_cols,
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": BG_CANVAS,
                        "textFormat": {
                            "foregroundColor": TXT_PRIMARY,
                            "fontFamily": "Inter",
                            "bold": False,
                            "fontSize": 10,
                        },
                        "verticalAlignment": "MIDDLE",
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat,verticalAlignment)",
            }
        },

        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "ROWS",
                    "startIndex": 0,
                    "endIndex": canvas_rows,
                },
                "properties": {"pixelSize": 26},
                "fields": "pixelSize",
            }
        },
    ]


    for col_idx in range(num_cols):
        mod = col_idx % 4
        px = 185 if mod == 0 else (50 if mod == 1 else 26)
        requests.append(
            {
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": sheet_id,
                        "dimension": "COLUMNS",
                        "startIndex": col_idx,
                        "endIndex": col_idx + 1,
                    },
                    "properties": {"pixelSize": px},
                    "fields": "pixelSize",
                }
            }
        )

    for hint in hints:
        htype = hint["type"]
        if htype == "champion":
            row, col = hint["row"], hint["col"]
            requests.append(
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row,
                            "endRowIndex": row + 1,
                            "startColumnIndex": col,
                            "endColumnIndex": col + 2,
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "backgroundColor": GOLD_BG,
                                "textFormat": {
                                    "foregroundColor": GOLD_TXT,
                                    "bold": True,
                                    "fontSize": 11,
                                },
                            }
                        },
                        "fields": "userEnteredFormat(backgroundColor,textFormat)",
                    }
                }
            )
            requests.append(
                {
                    "updateBorders": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row,
                            "endRowIndex": row + 1,
                            "startColumnIndex": col,
                            "endColumnIndex": col + 2,
                        },
                        "top": {"style": "SOLID_MEDIUM", "color": GOLD_BORDER},
                        "bottom": {"style": "SOLID_MEDIUM", "color": GOLD_BORDER},
                        "left": {"style": "SOLID_MEDIUM", "color": GOLD_BORDER},
                        "right": {"style": "SOLID_MEDIUM", "color": GOLD_BORDER},
                    }
                }
            )
        elif htype == "runner_up":
            row, col = hint["row"], hint["col"]
            requests.append(
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row,
                            "endRowIndex": row + 1,
                            "startColumnIndex": col,
                            "endColumnIndex": col + 2,
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "backgroundColor": BG_SECTION,
                                "textFormat": {
                                    "foregroundColor": TXT_PRIMARY,
                                    "bold": True,
                                    "fontSize": 10,
                                },
                            }
                        },
                        "fields": "userEnteredFormat(backgroundColor,textFormat)",
                    }
                }
            )
        elif htype == "section_title":
            row = hint["row"]
            requests.append(
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row,
                            "endRowIndex": row + 1,
                            "startColumnIndex": 0,
                            "endColumnIndex": hint["cols"],
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "backgroundColor": BG_HEADER,
                                "textFormat": {
                                    "foregroundColor": TXT_WHITE,
                                    "bold": True,
                                    "fontSize": 11,
                                },
                            }
                        },
                        "fields": "userEnteredFormat(backgroundColor,textFormat)",
                    }
                }
            )
        elif htype in {"header", "sub_header"}:
            row = hint["row"]
            bg = BG_SECTION if htype == "header" else BG_CARD
            requests.append(
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row,
                            "endRowIndex": row + 1,
                            "startColumnIndex": 0,
                            "endColumnIndex": hint["cols"],
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "backgroundColor": bg,
                                "textFormat": {
                                    "foregroundColor": TXT_WHITE,
                                    "bold": True,
                                    "fontSize": 10,
                                },
                                "horizontalAlignment": "CENTER",
                            }
                        },
                        "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)",
                    }
                }
            )
        elif htype == "match_box":
            row, col = hint["row"], hint["col"]

            requests.append(
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row,
                            "endRowIndex": row + 2,
                            "startColumnIndex": col,
                            "endColumnIndex": col + 1,
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "backgroundColor": BG_CARD,
                                "textFormat": {"foregroundColor": TXT_PRIMARY, "fontSize": 10},
                            }
                        },
                        "fields": "userEnteredFormat(backgroundColor,textFormat)",
                    }
                }
            )

            requests.append(
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row,
                            "endRowIndex": row + 2,
                            "startColumnIndex": col + 1,
                            "endColumnIndex": col + 2,
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "backgroundColor": BG_SCORE,
                                "textFormat": {
                                    "foregroundColor": TXT_WHITE,
                                    "bold": True,
                                    "fontSize": 10,
                                },
                                "horizontalAlignment": "CENTER",
                            }
                        },
                        "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)",
                    }
                }
            )

            requests.append(
                {
                    "updateBorders": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row,
                            "endRowIndex": row + 2,
                            "startColumnIndex": col,
                            "endColumnIndex": col + 2,
                        },
                        "top": {"style": "SOLID", "color": BORDER_CARD},
                        "bottom": {"style": "SOLID", "color": BORDER_CARD},
                        "left": {"style": "SOLID", "color": BORDER_CARD},
                        "right": {"style": "SOLID", "color": BORDER_CARD},
                        "innerHorizontal": {"style": "SOLID", "color": BORDER_SUBTLE},
                        "innerVertical": {"style": "SOLID", "color": BORDER_SUBTLE},
                    }
                }
            )
        elif htype == "match_status":
            row, col = hint["row"], hint["col"]
            requests.append(
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row,
                            "endRowIndex": row + 1,
                            "startColumnIndex": col,
                            "endColumnIndex": col + 2,
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "textFormat": {
                                    "foregroundColor": TXT_MUTED,
                                    "fontSize": 8,
                                    "italic": True,
                                }
                            }
                        },
                        "fields": "userEnteredFormat.textFormat",
                    }
                }
            )
        elif htype == "winner":
            row, col = hint["row"], hint["col"]
            requests.append(
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row,
                            "endRowIndex": row + 1,
                            "startColumnIndex": col,
                            "endColumnIndex": col + 2,
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "backgroundColor": WIN_BG,
                                "textFormat": {
                                    "foregroundColor": WIN_TXT,
                                    "bold": True,
                                },
                            }
                        },
                        "fields": "userEnteredFormat(backgroundColor,textFormat)",
                    }
                }
            )
        elif htype == "connector":
            r_from = hint["row_from"]
            r_to = hint["row_to"]
            c_left = hint["col_left"]
            c_right = hint["col_right"]
            line_color = BORDER_LINE_WIN if hint.get("active") else BORDER_LINE
            style = "SOLID_MEDIUM" if hint.get("active") else "SOLID"


            requests.append(
                {
                    "updateBorders": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": r_from,
                            "endRowIndex": r_from + 1,
                            "startColumnIndex": c_left,
                            "endColumnIndex": c_left + 1,
                        },
                        "bottom": {"style": style, "color": line_color},
                    }
                }
            )

            top_r = min(r_from, r_to) + 1
            bot_r = max(r_from, r_to) + 1
            if top_r < bot_r:
                requests.append(
                    {
                        "updateBorders": {
                            "range": {
                                "sheetId": sheet_id,
                                "startRowIndex": top_r,
                                "endRowIndex": bot_r,
                                "startColumnIndex": c_left,
                                "endColumnIndex": c_left + 1,
                            },
                            "right": {"style": style, "color": line_color},
                        }
                    }
                )

            requests.append(
                {
                    "updateBorders": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": r_to,
                            "endRowIndex": r_to + 1,
                            "startColumnIndex": c_right,
                            "endColumnIndex": c_right + 1,
                        },
                        "bottom": {"style": style, "color": line_color},
                    }
                }
            )

    return requests
