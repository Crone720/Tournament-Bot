from __future__ import annotations

import hmac
import logging
import secrets
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlencode

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from api.auth import (
    OAUTH_STATE_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    SESSION_COOKIE_PATH,
    SESSION_TTL_SECONDS,
    SessionUser,
    create_session_token,
    require_session,
)
from api.discord_rest import (
    ADMIN_BIT,
    DiscordRestClient,
    build_avatar_url,
    build_guild_icon_url,
)
from api.schemas import (
    AccessPolicyUpdateRequest,
    FieldRejectRequest,
    GuildSettingsUpdateRequest,
    MatchPauseRequest,
    MatchScoreRequest,
    RegistrationReviewRequest,
    TeamMemberReviewRequest,
    TournamentCreateRequest,
    TournamentPublishRequest,
    TournamentStatusRequest,
    TournamentUpdateRequest,
)
from core.config import get_settings
from core.constants import (
    BRACKET_TYPE_LABELS,
    MATCH_FORMAT_LABELS,
    MATCH_STATUS_LABELS,
    REGISTRATION_STATUS_LABELS,
    STATUS_LABELS,
    TOURNAMENT_TYPE_LABELS,
    SyncTaskType,
    TournamentStatus,
)
from core.dependencies import ServiceContainer
from core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    TournamentBotError,
)
from core.logger import setup_logging
from core.time_parser import parse_datetime_input
from core.validators import (
    extract_spreadsheet_id,
    validate_channel_id,
    validate_hex_color,
)
from database.models.participant import TournamentParticipant
from database.repositories.participant_repo import ParticipantRepository
from database.repositories.tournament_repo import TournamentRepository
from services.registration_service import REJECTABLE_FIELDS

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if not settings.api_session_secret or len(settings.api_session_secret) < 16:
        raise RuntimeError(
            "API_SESSION_SECRET must be configured (>= 16 chars) before starting the API."
        )
    setup_logging(level=settings.log_level)
    services = ServiceContainer.build(settings)
    discord_rest = DiscordRestClient(settings)
    app.state.services = services
    app.state.discord = discord_rest
    app.state.settings = settings
    logger.info("Tournament Web API initialized.")
    try:
        yield
    finally:
        await discord_rest.close()
        await services.close()
        logger.info("Tournament Web API shut down cleanly.")


app = FastAPI(title="TournamentBot API", version="1.0.0", lifespan=lifespan)

_cors_origins = [
    o.strip() for o in get_settings().api_cors_origins.split(",") if o.strip()
] or ["https://example.com"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(TournamentBotError)
async def domain_error_handler(_request: Request, exc: TournamentBotError) -> JSONResponse:
    code = status.HTTP_400_BAD_REQUEST
    if isinstance(exc, NotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, PermissionDeniedError):
        code = status.HTTP_403_FORBIDDEN
    elif isinstance(exc, ConflictError):
        code = status.HTTP_409_CONFLICT
    return JSONResponse(status_code=code, content={"detail": exc.message, "code": exc.code})


def _services(request: Request) -> ServiceContainer:
    return request.app.state.services


def _discord(request: Request) -> DiscordRestClient:
    return request.app.state.discord


async def _get_admin_guild_ids(request: Request, user: SessionUser) -> dict[int, dict[str, Any]]:

    discord = _discord(request)
    services = _services(request)
    bot_guilds = await discord.get_bot_guilds()
    user_guilds = await discord.get_oauth_guilds(user.access_token)
    owner_id = request.app.state.settings.bot_owner_id

    allowed: dict[int, dict[str, Any]] = {}
    for g in user_guilds:
        gid = int(g["id"])
        if gid not in bot_guilds:
            continue
        perms = int(g.get("permissions", 0))
        is_guild_owner = bool(g.get("owner"))
        is_discord_admin = bool(perms & ADMIN_BIT)
        can_access = await services.guilds.check_user_access(
            gid,
            user.user_id,
            is_guild_owner=is_guild_owner,
            is_discord_admin=is_discord_admin,
            bot_owner_id=owner_id or 0,
        )
        if can_access:
            allowed[gid] = {
                "id": str(gid),
                "name": g["name"],
                "icon_url": build_guild_icon_url(gid, g.get("icon")),
                "is_owner": is_guild_owner,
            }
    return allowed


async def _require_guild_admin(request: Request, user: SessionUser, guild_id: int) -> dict[str, Any]:
    allowed = await _get_admin_guild_ids(request, user)
    if guild_id not in allowed:
        raise PermissionDeniedError("У вас нет прав администратора на этом сервере или бот на нём отсутствует.")
    return allowed[guild_id]


async def _enrich_participant(
    discord: DiscordRestClient, p: TournamentParticipant
) -> dict[str, Any]:

    if p.team is not None and p.team.members:
        members_data = []
        for m in p.team.members:
            prof = await discord.get_user_profile(m.user_id, m.username)
            members_data.append(
                {
                    "id": m.id,
                    "user_id": str(m.user_id),
                    "username": prof["username"],
                    "global_name": prof["global_name"],
                    "avatar_url": prof["avatar_url"],
                    "game_nick": m.game_nick,
                    "is_captain": m.is_captain,
                    "is_substitute": m.is_substitute,
                    "role_tag": m.role_tag,
                    "member_status": m.member_status.value,
                    "rank_mmr": m.rank_mmr,
                }
            )
        captain = next((m for m in members_data if m["is_captain"]), members_data[0])
        return {
            "id": p.id,
            "display_name": p.team.name or p.display_name,
            "seed": p.seed,
            "group_label": p.group_label,
            "points": p.points,
            "wins": p.wins,
            "losses": p.losses,
            "is_disqualified": p.is_disqualified,
            "is_team": True,
            "team_id": p.team.id,
            "user_id": captain["user_id"],
            "username": captain["username"],
            "global_name": captain["global_name"],
            "avatar_url": p.team.avatar_url or captain["avatar_url"],
            "members": members_data,
        }

    uid = p.user_id or (p.registration.user_id if p.registration else None)
    uname = p.registration.username if p.registration else p.display_name
    prof = await discord.get_user_profile(uid, uname)
    return {
        "id": p.id,
        "display_name": p.display_name,
        "seed": p.seed,
        "group_label": p.group_label,
        "points": p.points,
        "wins": p.wins,
        "losses": p.losses,
        "is_disqualified": p.is_disqualified,
        "is_team": False,
        "user_id": prof["user_id"],
        "username": prof["username"],
        "global_name": prof["global_name"],
        "avatar_url": prof["avatar_url"],
        "members": [],
    }


def _serialize_tournament_summary(t: Any, reg_count: int) -> dict[str, Any]:
    return {
        "id": t.id,
        "public_code": t.public_code,
        "guild_id": str(t.guild_id),
        "author_id": str(t.author_id),
        "author_name": t.author_name,
        "name": t.name,
        "description": t.description,
        "rules": t.rules,
        "prize_pool": t.prize_pool,
        "top_image_url": t.top_image_url,
        "bottom_image_url": t.bottom_image_url,
        "thumbnail_url": t.thumbnail_url,
        "embed_color": f"#{t.embed_color:06X}",
        "tournament_type": t.tournament_type.value,
        "tournament_type_label": TOURNAMENT_TYPE_LABELS[t.tournament_type],
        "team_size": t.team_size,
        "substitutes_count": t.substitutes_count,
        "match_format": t.match_format.value,
        "match_format_label": MATCH_FORMAT_LABELS[t.match_format],
        "bracket_type": t.bracket_type.value,
        "bracket_type_label": BRACKET_TYPE_LABELS[t.bracket_type],
        "status": t.status.value,
        "status_label": STATUS_LABELS[t.status],
        "winners_count": t.settings.winners_count if t.settings else 1,
        "max_registrations": t.settings.max_registrations if t.settings else None,
        "seeding_mode": t.settings.seeding_mode.value if t.settings else "random",
        "auto_accept_registrations": (
            t.settings.auto_accept_registrations if t.settings else False
        ),
        "google_spreadsheet_id": t.settings.google_spreadsheet_id if t.settings else None,
        "registration_end_at": t.registration_end_at.isoformat() if t.registration_end_at else None,
        "start_at": t.start_at.isoformat() if t.start_at else None,
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        "published_channel_id": str(t.published_channel_id) if t.published_channel_id else None,
        "published_message_id": str(t.published_message_id) if t.published_message_id else None,
        "reg_count": reg_count,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


async def _serialize_bracket_payload(
    services: ServiceContainer,
    discord: DiscordRestClient,
    tournament_id: int,
) -> dict[str, Any]:
    bracket = await services.brackets.get_active_bracket(tournament_id)
    async with services.db.session() as session:
        participants = await ParticipantRepository(session).list_by_tournament(
            tournament_id, include_disqualified=True
        )

    p_enriched: dict[int, dict[str, Any]] = {}
    for p in participants:
        p_enriched[p.id] = await _enrich_participant(discord, p)


    raw_winners = await services.brackets.get_tournament_winners(tournament_id)

    winners_rich: list[dict[str, Any]] = []
    if bracket and bracket.winner_participant_id:
        t = await services.tournaments.get_tournament(tournament_id)
        limit = t.settings.winners_count if t.settings else 1
        ordered_ids: list[int] = []
        if bracket.winner_participant_id in p_enriched:
            ordered_ids.append(bracket.winner_participant_id)
        if (
            bracket.runner_up_participant_id
            and bracket.runner_up_participant_id in p_enriched
            and bracket.runner_up_participant_id not in ordered_ids
        ):
            ordered_ids.append(bracket.runner_up_participant_id)
        if len(ordered_ids) < limit:

            for p in participants:
                if p.id not in ordered_ids:
                    ordered_ids.append(p.id)
                if len(ordered_ids) >= limit:
                    break
        for idx, pid in enumerate(ordered_ids[: len(raw_winners) or limit], start=1):
            if pid in p_enriched:
                winners_rich.append({"place": idx, "participant": p_enriched[pid]})

    rounds_data: list[dict[str, Any]] = []
    if bracket is not None:
        for rnd in bracket.rounds:
            matches_data = []
            for bm in rnd.bracket_matches:
                m = bm.match
                matches_data.append(
                    {
                        "id": m.id,
                        "match_number": m.match_number,
                        "round_number": m.round_number,
                        "section": m.section.value,
                        "group_label": m.group_label,
                        "position": bm.position,
                        "participant1": p_enriched.get(m.participant1_id)
                        if m.participant1_id
                        else None,
                        "participant2": p_enriched.get(m.participant2_id)
                        if m.participant2_id
                        else None,
                        "winner_id": m.winner_id,
                        "score_p1": m.score_p1,
                        "score_p2": m.score_p2,
                        "is_bye": m.is_bye,
                        "is_paused": m.is_paused,
                        "status": m.status.value,
                        "status_label": MATCH_STATUS_LABELS[m.status],
                        "next_winner_match_id": bm.next_winner_match_id,
                        "next_loser_match_id": bm.next_loser_match_id,
                    }
                )
            rounds_data.append(
                {
                    "id": rnd.id,
                    "section": rnd.section.value,
                    "round_number": rnd.round_number,
                    "name": rnd.name,
                    "group_label": rnd.group_label,
                    "matches": matches_data,
                }
            )

    return {
        "has_bracket": bracket is not None,
        "bracket_type": bracket.bracket_type.value if bracket else None,
        "winner_participant_id": bracket.winner_participant_id if bracket else None,
        "runner_up_participant_id": bracket.runner_up_participant_id if bracket else None,
        "winners": winners_rich,
        "participants": list(p_enriched.values()),
        "rounds": rounds_data,
    }


async def _refresh_discord_announcement(
    request: Request, tournament_id: int
) -> None:
    services = _services(request)
    discord = _discord(request)
    t = await services.tournaments.get_tournament(tournament_id)
    if not t.published_channel_id or not t.published_message_id:
        return
    reg_count = await services.tournaments.count_active_registrations(tournament_id)
    winners = await services.brackets.get_tournament_winners(tournament_id)
    await discord.edit_tournament_message(t, reg_count=reg_count, winners=winners)


@app.get("/api/health")
async def health(request: Request) -> dict[str, Any]:
    db_ok = await _services(request).db.ping()
    return {"status": "ok", "db": db_ok}


@app.get("/api/auth/login")
async def auth_login(request: Request) -> RedirectResponse:
    s = request.app.state.settings
    oauth_state = secrets.token_urlsafe(24)
    params = urlencode(
        {
            "client_id": s.discord_client_id,
            "response_type": "code",
            "redirect_uri": s.discord_redirect_uri,
            "scope": "identify guilds guilds.members.read",
            "state": oauth_state,
        }
    )
    resp = RedirectResponse(url=f"https://discord.com/oauth2/authorize?{params}", status_code=302)
    resp.set_cookie(
        key=OAUTH_STATE_COOKIE_NAME,
        value=oauth_state,
        max_age=300,
        httponly=True,
        secure=True,
        samesite="lax",
        path=SESSION_COOKIE_PATH,
    )
    return resp


@app.get("/api/auth/callback")
async def auth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    stored_state: str | None = Cookie(default=None, alias=OAUTH_STATE_COOKIE_NAME),
) -> RedirectResponse:
    s = request.app.state.settings
    if not code or not state or not stored_state or not hmac.compare_digest(state, stored_state):
        err_resp = RedirectResponse(url=f"{s.web_base_url}/?auth_error=invalid_state", status_code=302)
        err_resp.delete_cookie(key=OAUTH_STATE_COOKIE_NAME, path=SESSION_COOKIE_PATH)
        return err_resp

    discord = _discord(request)
    token_data = await discord.exchange_code(code)
    access_token = token_data["access_token"]
    u = await discord.get_oauth_user(access_token)
    uid = int(u["id"])

    session_user = SessionUser(
        user_id=uid,
        username=u.get("username", f"user_{uid}"),
        global_name=u.get("global_name"),
        avatar_url=build_avatar_url(uid, u.get("avatar"), size=128),
        access_token=access_token,
    )
    cookie_val = create_session_token(session_user)
    resp = RedirectResponse(url=f"{s.web_base_url}/dashboard", status_code=302)
    resp.delete_cookie(key=OAUTH_STATE_COOKIE_NAME, path=SESSION_COOKIE_PATH)
    resp.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=cookie_val,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=True,
        samesite="lax",
        path=SESSION_COOKIE_PATH,
    )
    return resp


@app.get("/api/auth/me")
async def auth_me(user: SessionUser = Depends(require_session)) -> dict[str, Any]:
    return {
        "user_id": str(user.user_id),
        "username": user.username,
        "global_name": user.global_name,
        "avatar_url": user.avatar_url,
    }


@app.post("/api/auth/logout")
async def auth_logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path=SESSION_COOKIE_PATH)
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@app.get("/api/guilds")
async def list_guilds(
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    allowed = await _get_admin_guild_ids(request, user)
    services = _services(request)
    guilds_out = []
    for gid, ginfo in allowed.items():
        _, total = await services.tournaments.list_tournaments(gid, page=1, page_size=1)
        guilds_out.append({**ginfo, "tournament_count": total})
    guilds_out.sort(key=lambda g: g["name"].lower())
    return {
        "guilds": guilds_out,
        "service_account_email": services.sheets_client.service_account_email,
    }


@app.get("/api/guilds/{guild_id}/channels")
async def list_guild_channels(
    guild_id: int,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    await _require_guild_admin(request, user, guild_id)
    channels = await _discord(request).get_guild_text_channels(guild_id)
    return {"channels": channels}


def _serialize_guild_settings(
    gs: Any, services: ServiceContainer, *, is_owner: bool = False
) -> dict[str, Any]:
    return {
        "guild_id": str(gs.guild_id),
        "is_owner": is_owner,
        "access_mode": gs.access_mode or "admins",
        "allowed_user_ids": [str(uid) for uid in (gs.allowed_user_ids or [])],
        "tournaments_per_page": gs.tournaments_per_page,
        "default_timezone": gs.default_timezone,
        "log_channel_id": str(gs.log_channel_id) if gs.log_channel_id else "",
        "google_spreadsheet_id": gs.google_spreadsheet_id or "",
        "bot_default_spreadsheet_id": services.sheets_client.default_spreadsheet_id or "",
        "has_custom_google_key": bool(gs.google_service_account_json_enc),
        "effective_sa_email": (
            gs.google_service_account_email or services.sheets_client.service_account_email or ""
        ),
        "bot_default_sa_email": services.sheets_client.service_account_email or "",
        "notifications_enabled": gs.notifications_enabled,
        "invitations_enabled": gs.invitations_enabled,
        "invitation_expire_hours": gs.invitation_expire_hours,
        "allow_team_leave": gs.allow_team_leave,
        "auto_sync_sheets": gs.auto_sync_sheets,
        "time_display_format": gs.time_display_format,
    }


@app.get("/api/guilds/{guild_id}/settings")
async def get_guild_settings(
    guild_id: int,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    guild_info = await _require_guild_admin(request, user, guild_id)
    services = _services(request)
    gs = await services.guilds.get_settings(guild_id, guild_info["name"])
    return {
        "settings": _serialize_guild_settings(
            gs, services, is_owner=bool(guild_info.get("is_owner"))
        )
    }


@app.patch("/api/guilds/{guild_id}/settings")
async def update_guild_settings(
    guild_id: int,
    body: GuildSettingsUpdateRequest,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    guild_info = await _require_guild_admin(request, user, guild_id)
    services = _services(request)

    log_ch: int | None = None
    clear_log = body.clear_log_channel
    if body.log_channel_id is not None:
        raw = body.log_channel_id.strip()
        if not raw:
            clear_log = True
        else:
            log_ch = validate_channel_id(raw)

    gs = await services.guilds.update_settings(
        guild_id,
        user.user_id,
        guild_name=guild_info["name"],
        tournaments_per_page=body.tournaments_per_page,
        default_timezone=body.default_timezone,
        log_channel_id=log_ch,
        clear_log_channel=clear_log,
        google_spreadsheet_id=body.google_spreadsheet_id,
        google_service_account_json=body.google_service_account_json,
        clear_google_service_account=body.clear_google_service_account,
        notifications_enabled=body.notifications_enabled,
        invitations_enabled=body.invitations_enabled,
        invitation_expire_hours=body.invitation_expire_hours,
        allow_team_leave=body.allow_team_leave,
        auto_sync_sheets=body.auto_sync_sheets,
        time_display_format=body.time_display_format,
    )
    return {
        "settings": _serialize_guild_settings(
            gs, services, is_owner=bool(guild_info.get("is_owner"))
        )
    }


@app.patch("/api/guilds/{guild_id}/access")
async def update_guild_access_policy(
    guild_id: int,
    body: AccessPolicyUpdateRequest,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    guild_info = await _require_guild_admin(request, user, guild_id)
    if not guild_info.get("is_owner"):
        raise PermissionDeniedError(
            "Только владелец сервера Discord может изменять права доступа к боту."
        )
    parsed_ids: list[int] = []
    for raw_id in body.allowed_user_ids:
        cleaned = raw_id.strip()
        if cleaned and cleaned.isdigit():
            parsed_ids.append(int(cleaned))
    services = _services(request)
    gs = await services.guilds.update_access_policy(
        guild_id,
        user.user_id,
        is_guild_owner=True,
        access_mode=body.access_mode,
        allowed_user_ids=parsed_ids,
        guild_name=guild_info["name"],
    )
    return {"settings": _serialize_guild_settings(gs, services, is_owner=True)}


@app.get("/api/guilds/{guild_id}/tournaments")
async def list_guild_tournaments(
    guild_id: int,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    await _require_guild_admin(request, user, guild_id)
    items, total = await _services(request).tournaments.list_tournaments(
        guild_id, page=1, page_size=100
    )
    return {
        "total": total,
        "tournaments": [_serialize_tournament_summary(t, cnt) for t, cnt in items],
    }


@app.post("/api/guilds/{guild_id}/tournaments")
async def create_tournament(
    guild_id: int,
    body: TournamentCreateRequest,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    guild_info = await _require_guild_admin(request, user, guild_id)
    services = _services(request)
    color = validate_hex_color(body.embed_color or "", optional=True)

    t = await services.tournaments.create_tournament(
        guild_id=guild_id,
        guild_name=guild_info["name"],
        author_id=user.user_id,
        author_name=user.username,
        name=body.name,
        description=body.description,
        rules=body.rules,
        prize_pool=body.prize_pool,
        tournament_type=body.tournament_type,
        team_size=body.team_size,
        substitutes_count=body.substitutes_count,
        match_format=body.match_format,
        bracket_type=body.bracket_type,
        top_image_url=body.top_image_url,
        bottom_image_url=body.bottom_image_url,
        thumbnail_url=body.thumbnail_url,
        embed_color=color,
        winners_count=body.winners_count,
    )

    if body.google_spreadsheet_url and body.google_spreadsheet_url.strip():
        sid = extract_spreadsheet_id(body.google_spreadsheet_url)
        sa_info, _ = await services.spreadsheets.resolve_guild_sheets_context(guild_id)
        await services.sheets_client.check_connection(sid, sa_info=sa_info)
        t = await services.tournaments.set_spreadsheet_id(t.id, user.user_id, sid)
        await services.spreadsheets.sync_tournament(
            t.id, SyncTaskType.FULL_SYNC, spreadsheet_id_override=sid
        )

    return {"tournament": _serialize_tournament_summary(t, 0)}


@app.get("/api/tournaments/{tournament_id}")
async def get_tournament_detail(
    tournament_id: int,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    services = _services(request)
    discord = _discord(request)
    t = await services.tournaments.get_tournament(tournament_id)
    await _require_guild_admin(request, user, t.guild_id)

    reg_count = await services.tournaments.count_active_registrations(t.id)
    regs = await services.registrations.list_registrations(t.id)

    regs_out = []
    for r in regs:
        prof = await discord.get_user_profile(r.user_id, r.username)
        team_members = []
        if r.team and r.team.members:
            for m in r.team.members:
                m_prof = await discord.get_user_profile(m.user_id, m.username)
                team_members.append(
                    {
                        "id": m.id,
                        "user_id": str(m.user_id),
                        "username": m_prof["username"],
                        "avatar_url": m_prof["avatar_url"],
                        "full_name": m.full_name,
                        "game_nick": m.game_nick,
                        "age": m.age,
                        "rank_mmr": m.rank_mmr,
                        "profile_url": m.profile_url,
                        "is_captain": m.is_captain,
                        "is_substitute": m.is_substitute,
                        "role_tag": m.role_tag,
                        "member_status": m.member_status.value,
                        "member_status_label": REGISTRATION_STATUS_LABELS[m.member_status],
                    }
                )
        regs_out.append(
            {
                "id": r.id,
                "user_id": str(r.user_id),
                "username": prof["username"],
                "global_name": prof["global_name"],
                "avatar_url": prof["avatar_url"],
                "full_name": r.full_name,
                "age": r.age,
                "game_nick": r.game_nick,
                "timezone": r.timezone,
                "profile_url": r.profile_url,
                "rank_mmr": r.rank_mmr,
                "status": r.status.value,
                "status_label": REGISTRATION_STATUS_LABELS[r.status],
                "team_id": r.team.id if r.team else None,
                "team_name": r.team.name if r.team else None,
                "team_avatar_url": r.team.avatar_url if r.team else None,
                "team_members": team_members,
                "pending_fix_field": r.pending_fix_field,
                "pending_fix_field_label": (
                    REJECTABLE_FIELDS.get(r.pending_fix_field, r.pending_fix_field)
                    if r.pending_fix_field
                    else None
                ),
                "pending_fix_reason": r.pending_fix_reason,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )

    bracket_data = await _serialize_bracket_payload(services, discord, t.id)
    _, eff_email = await services.spreadsheets.resolve_guild_sheets_context(t.guild_id)
    return {
        "tournament": _serialize_tournament_summary(t, reg_count),
        "registrations": regs_out,
        "bracket": bracket_data,
        "service_account_email": eff_email,
    }


@app.patch("/api/tournaments/{tournament_id}")
async def update_tournament(
    tournament_id: int,
    body: TournamentUpdateRequest,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    services = _services(request)
    t = await services.tournaments.get_tournament(tournament_id)
    await _require_guild_admin(request, user, t.guild_id)

    color = (
        validate_hex_color(body.embed_color, optional=True)
        if body.embed_color is not None
        else None
    )
    t = await services.tournaments.update_tournament(
        tournament_id,
        user.user_id,
        name=body.name,
        description=body.description,
        rules=body.rules,
        prize_pool=body.prize_pool,
        top_image_url=body.top_image_url,
        bottom_image_url=body.bottom_image_url,
        thumbnail_url=body.thumbnail_url,
        embed_color=color,
        tournament_type=body.tournament_type,
        team_size=body.team_size,
        substitutes_count=body.substitutes_count,
        match_format=body.match_format,
        bracket_type=body.bracket_type,
        seeding_mode=body.seeding_mode,
        max_registrations=body.max_registrations,
        auto_accept_registrations=body.auto_accept_registrations,
        winners_count=body.winners_count,
    )

    if body.google_spreadsheet_url is not None and body.google_spreadsheet_url.strip():
        sid = extract_spreadsheet_id(body.google_spreadsheet_url)
        sa_info, _ = await services.spreadsheets.resolve_guild_sheets_context(t.guild_id)
        await services.sheets_client.check_connection(sid, sa_info=sa_info)
        t = await services.tournaments.set_spreadsheet_id(t.id, user.user_id, sid)
        await services.spreadsheets.sync_tournament(
            t.id, SyncTaskType.FULL_SYNC, spreadsheet_id_override=sid
        )

    await _refresh_discord_announcement(request, t.id)
    reg_count = await services.tournaments.count_active_registrations(t.id)
    return {"tournament": _serialize_tournament_summary(t, reg_count)}


@app.post("/api/tournaments/{tournament_id}/publish")
async def publish_tournament(
    tournament_id: int,
    body: TournamentPublishRequest,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    services = _services(request)
    discord = _discord(request)
    t = await services.tournaments.get_tournament(tournament_id)
    await _require_guild_admin(request, user, t.guild_id)

    reg_end = parse_datetime_input(body.registration_end, default_tz=body.timezone)
    start_at = parse_datetime_input(body.start_at, default_tz=body.timezone)
    channel_id = validate_channel_id(body.channel_id)


    guild_channels = await discord.get_guild_text_channels(t.guild_id)
    if str(channel_id) not in {c["id"] for c in guild_channels}:
        raise PermissionDeniedError("Указанный канал не принадлежит этому серверу Discord.")

    t = await services.tournaments.open_registration(
        tournament_id,
        user.user_id,
        registration_end_at=reg_end,
        start_at=start_at,
        channel_id=channel_id,
    )
    reg_count = await services.tournaments.count_active_registrations(t.id)
    msg_id = await discord.publish_tournament_message(channel_id, t, reg_count=reg_count)
    t = await services.tournaments.set_published_message(t.id, channel_id, msg_id)
    return {"tournament": _serialize_tournament_summary(t, reg_count)}


@app.post("/api/tournaments/{tournament_id}/status")
async def change_tournament_status(
    tournament_id: int,
    body: TournamentStatusRequest,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    services = _services(request)
    t = await services.tournaments.get_tournament(tournament_id)
    await _require_guild_admin(request, user, t.guild_id)

    if body.action == "start":
        await services.brackets.generate_bracket(
            tournament_id, user.user_id, seeding_mode=body.seeding_mode
        )
        t = await services.tournaments.get_tournament(tournament_id)
    elif body.action == "close_registration":
        t = await services.tournaments.transition_status(
            tournament_id, TournamentStatus.REGISTRATION_CLOSED, user.user_id
        )
    elif body.action == "complete":
        t = await services.tournaments.transition_status(
            tournament_id, TournamentStatus.COMPLETED, user.user_id
        )
    elif body.action == "cancel":
        t = await services.tournaments.transition_status(
            tournament_id, TournamentStatus.CANCELLED, user.user_id
        )
    elif body.action == "reopen":
        t = await services.tournaments.transition_status(
            tournament_id, TournamentStatus.REGISTRATION_OPEN, user.user_id
        )
    else:
        raise HTTPException(status_code=400, detail=f"Неизвестное действие: {body.action}")

    await _refresh_discord_announcement(request, t.id)
    reg_count = await services.tournaments.count_active_registrations(t.id)
    return {"tournament": _serialize_tournament_summary(t, reg_count)}


@app.delete("/api/tournaments/{tournament_id}")
async def delete_tournament(
    tournament_id: int,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    services = _services(request)
    t = await services.tournaments.get_tournament(tournament_id)
    await _require_guild_admin(request, user, t.guild_id)
    name = await services.tournaments.delete_tournament(tournament_id, user.user_id)
    return {"deleted": name}


@app.post("/api/tournaments/{tournament_id}/registrations/{registration_id}/status")
async def review_registration(
    tournament_id: int,
    registration_id: int,
    body: RegistrationReviewRequest,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    services = _services(request)
    t = await services.tournaments.get_tournament(tournament_id)
    await _require_guild_admin(request, user, t.guild_id)


    existing_reg = await services.registrations.get_registration(registration_id)
    if existing_reg.tournament_id != tournament_id:
        raise NotFoundError(f"Заявка #{registration_id} не найдена в турнире #{tournament_id}.")

    reg = await services.registrations.review_registration(
        registration_id, body.status, user.user_id, note=body.note
    )
    await _refresh_discord_announcement(request, tournament_id)
    return {"id": reg.id, "status": reg.status.value}


@app.post("/api/tournaments/{tournament_id}/teams/{team_id}/members/{member_id}/status")
async def review_team_member(
    tournament_id: int,
    team_id: int,
    member_id: int,
    body: TeamMemberReviewRequest,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    services = _services(request)
    t = await services.tournaments.get_tournament(tournament_id)
    await _require_guild_admin(request, user, t.guild_id)

    team = await services.teams.get_team(team_id)
    if team.tournament_id != tournament_id:
        raise NotFoundError(f"Команда #{team_id} не найдена в турнире #{tournament_id}.")

    member = await services.teams.review_team_member(
        team_id, member_id, body.status, user.user_id
    )
    return {"member_id": member.id, "member_status": member.member_status.value}


@app.post("/api/tournaments/{tournament_id}/registrations/{registration_id}/reject-field")
async def reject_registration_field(
    tournament_id: int,
    registration_id: int,
    body: FieldRejectRequest,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    services = _services(request)
    discord = _discord(request)
    t = await services.tournaments.get_tournament(tournament_id)
    guild_info = await _require_guild_admin(request, user, t.guild_id)

    existing_reg = await services.registrations.get_registration(registration_id)
    if existing_reg.tournament_id != tournament_id:
        raise NotFoundError(f"Заявка #{registration_id} не найдена в турнире #{tournament_id}.")

    reg, _current_val, field_label = await services.registrations.request_field_fix(
        registration_id, body.field_key, user.user_id, reason=body.reason
    )
    dm_sent = await discord.send_field_rejection_dm(
        reg.user_id,
        tournament_name=t.name,
        guild_name=guild_info["name"],
        guild_id=t.guild_id,
        reg_id=reg.id,
        field_key=body.field_key,
        field_label=field_label,
        reason=body.reason,
    )
    return {
        "id": reg.id,
        "pending_fix_field": reg.pending_fix_field,
        "field_label": field_label,
        "dm_sent": dm_sent,
    }


@app.post("/api/matches/{match_id}/start")
async def start_match(
    match_id: int,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    services = _services(request)
    m = await services.brackets.get_match(match_id)
    t = await services.tournaments.get_tournament(m.tournament_id)
    await _require_guild_admin(request, user, t.guild_id)
    m = await services.brackets.start_match(match_id, user.user_id)
    return {"match_id": m.id, "status": m.status.value}


@app.post("/api/matches/{match_id}/score")
async def update_match_score(
    match_id: int,
    body: MatchScoreRequest,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    services = _services(request)
    m = await services.brackets.get_match(match_id)
    t = await services.tournaments.get_tournament(m.tournament_id)
    await _require_guild_admin(request, user, t.guild_id)

    if body.confirm:
        m = await services.brackets.report_result(
            match_id,
            user.user_id,
            body.score_p1,
            body.score_p2,
            confirm=True,
            comment=body.comment,
        )
        await _refresh_discord_announcement(request, m.tournament_id)
    else:
        m = await services.brackets.update_live_score(
            match_id, user.user_id, body.score_p1, body.score_p2
        )
    return {
        "match_id": m.id,
        "status": m.status.value,
        "score_p1": m.score_p1,
        "score_p2": m.score_p2,
        "winner_id": m.winner_id,
    }


@app.post("/api/matches/{match_id}/pause")
async def pause_match(
    match_id: int,
    body: MatchPauseRequest,
    request: Request,
    user: SessionUser = Depends(require_session),
) -> dict[str, Any]:
    services = _services(request)
    m = await services.brackets.get_match(match_id)
    t = await services.tournaments.get_tournament(m.tournament_id)
    await _require_guild_admin(request, user, t.guild_id)
    m = await services.brackets.pause_match(match_id, user.user_id, paused=body.paused)
    return {"match_id": m.id, "is_paused": m.is_paused}


@app.get("/api/public/tournaments/{id_or_code}")
async def get_public_tournament_bracket(
    id_or_code: str,
    request: Request,
) -> dict[str, Any]:
    services = _services(request)
    discord = _discord(request)

    t = None
    if id_or_code.isdigit():
        try:
            t = await services.tournaments.get_tournament(int(id_or_code))
        except NotFoundError:
            t = None
    if t is None:
        async with services.db.session() as session:
            t = await TournamentRepository(session).get_by_public_code(id_or_code.upper())
    if t is None or t.status == TournamentStatus.DRAFT:
        raise NotFoundError(f"Турнир «{id_or_code}» не найден.")

    reg_count = await services.tournaments.count_active_registrations(t.id)
    bracket_data = await _serialize_bracket_payload(services, discord, t.id)
    return {
        "tournament": _serialize_tournament_summary(t, reg_count),
        "bracket": bracket_data,
        "is_live": t.status == TournamentStatus.IN_PROGRESS,
    }
