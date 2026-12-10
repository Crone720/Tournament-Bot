from __future__ import annotations

from pydantic import BaseModel, Field

from core.constants import (
    BracketType,
    MatchFormat,
    RegistrationStatus,
    SeedingMode,
    TournamentStatus,
    TournamentType,
)


class TournamentCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., min_length=1, max_length=4000)
    rules: str = Field(..., min_length=1, max_length=4000)
    prize_pool: str = Field(..., min_length=1, max_length=1000)
    tournament_type: TournamentType = TournamentType.SOLO
    team_size: int = Field(default=1, ge=1, le=20)
    substitutes_count: int = Field(default=0, ge=0, le=10)
    match_format: MatchFormat = MatchFormat.BO3
    bracket_type: BracketType = BracketType.SINGLE_ELIMINATION
    winners_count: int = Field(default=1, ge=1, le=16)
    top_image_url: str | None = None
    bottom_image_url: str | None = None
    thumbnail_url: str | None = None
    embed_color: str | None = None
    google_spreadsheet_url: str | None = None


class TournamentUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    rules: str | None = None
    prize_pool: str | None = None
    tournament_type: TournamentType | None = None
    team_size: int | None = None
    substitutes_count: int | None = Field(default=None, ge=0, le=10)
    match_format: MatchFormat | None = None
    bracket_type: BracketType | None = None
    seeding_mode: SeedingMode | None = None
    max_registrations: int | None = None
    auto_accept_registrations: bool | None = None
    winners_count: int | None = Field(default=None, ge=1, le=16)
    top_image_url: str | None = None
    bottom_image_url: str | None = None
    thumbnail_url: str | None = None
    embed_color: str | None = None
    google_spreadsheet_url: str | None = None


class TournamentPublishRequest(BaseModel):
    registration_end: str = Field(..., min_length=1)
    start_at: str = Field(..., min_length=1)
    timezone: str = Field(default="UTC")
    channel_id: str = Field(..., min_length=17)


class TournamentStatusRequest(BaseModel):
    action: str
    seeding_mode: SeedingMode | None = None


class RegistrationReviewRequest(BaseModel):
    status: RegistrationStatus
    note: str | None = None


class TeamMemberReviewRequest(BaseModel):
    status: RegistrationStatus


class FieldRejectRequest(BaseModel):
    field_key: str = Field(..., min_length=1, max_length=64)
    reason: str | None = Field(default=None, max_length=500)


class AccessPolicyUpdateRequest(BaseModel):
    access_mode: str = Field(..., pattern="^(admins|owner_only|custom_users)$")
    allowed_user_ids: list[str] = Field(default_factory=list)


class MatchScoreRequest(BaseModel):
    score_p1: int = Field(..., ge=0)
    score_p2: int = Field(..., ge=0)
    confirm: bool = True
    comment: str | None = None


class MatchPauseRequest(BaseModel):
    paused: bool


class GuildSettingsUpdateRequest(BaseModel):
    tournaments_per_page: int | None = Field(default=None, ge=1, le=15)
    default_timezone: str | None = None
    log_channel_id: str | None = None
    clear_log_channel: bool = False
    google_spreadsheet_id: str | None = None
    google_service_account_json: str | None = None
    clear_google_service_account: bool = False
    notifications_enabled: bool | None = None
    invitations_enabled: bool | None = None
    invitation_expire_hours: int | None = Field(default=None, ge=1, le=168)
    allow_team_leave: bool | None = None
    auto_sync_sheets: bool | None = None
    time_display_format: str | None = None
