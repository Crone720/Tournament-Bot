from __future__ import annotations

import time
from dataclasses import dataclass, field

from core.constants import (
    DEFAULT_ACCENT_COLOR,
    WIZARD_TTL_SECONDS,
    BracketType,
    MatchFormat,
    TournamentType,
)


@dataclass
class TournamentWizardDraft:


    guild_id: int
    user_id: int
    step: int = 1
    name: str = ""
    description: str = ""
    rules: str = ""
    prize_pool: str = ""
    top_image_url: str | None = None
    bottom_image_url: str | None = None
    thumbnail_url: str | None = None
    embed_color: int = DEFAULT_ACCENT_COLOR
    tournament_type: TournamentType | None = None
    team_size: int = 1
    substitutes_count: int = 0
    winners_count: int = 1
    match_format: MatchFormat | None = None
    bracket_type: BracketType | None = None
    updated_at: float = field(default_factory=time.monotonic)

    def touch(self) -> None:
        self.updated_at = time.monotonic()


@dataclass
class RegistrationDraft:


    tournament_id: int
    user_id: int
    mode: str
    invitation_id: int | None = None
    team_name: str = ""
    full_name: str = ""
    age: int = 18
    game_nick: str = ""
    timezone_str: str = "UTC"
    profile_url: str = ""
    rank_mmr: str = ""
    agreed_to_rules: bool = False
    updated_at: float = field(default_factory=time.monotonic)

    def touch(self) -> None:
        self.updated_at = time.monotonic()


class EphemeralStateStore:


    def __init__(self, ttl_seconds: int = WIZARD_TTL_SECONDS) -> None:
        self._ttl = ttl_seconds
        self._wizards: dict[tuple[int, int], TournamentWizardDraft] = {}
        self._reg_drafts: dict[tuple[int, int], RegistrationDraft] = {}

    def _cleanup(self) -> None:
        now = time.monotonic()
        expired_w = [k for k, v in self._wizards.items() if now - v.updated_at > self._ttl]
        for k in expired_w:
            del self._wizards[k]
        expired_r = [k for k, v in self._reg_drafts.items() if now - v.updated_at > self._ttl]
        for k in expired_r:
            del self._reg_drafts[k]

    def get_wizard(self, guild_id: int, user_id: int) -> TournamentWizardDraft:
        self._cleanup()
        key = (guild_id, user_id)
        draft = self._wizards.get(key)
        if draft is None:
            draft = TournamentWizardDraft(guild_id=guild_id, user_id=user_id)
            self._wizards[key] = draft
        draft.touch()
        return draft

    def reset_wizard(self, guild_id: int, user_id: int) -> TournamentWizardDraft:
        self._cleanup()
        draft = TournamentWizardDraft(guild_id=guild_id, user_id=user_id)
        self._wizards[(guild_id, user_id)] = draft
        return draft

    def clear_wizard(self, guild_id: int, user_id: int) -> None:
        self._wizards.pop((guild_id, user_id), None)

    def set_reg_draft(self, draft: RegistrationDraft) -> None:
        self._cleanup()
        draft.touch()
        self._reg_drafts[(draft.tournament_id, draft.user_id)] = draft

    def get_reg_draft(self, tournament_id: int, user_id: int) -> RegistrationDraft | None:
        self._cleanup()
        draft = self._reg_drafts.get((tournament_id, user_id))
        if draft is not None:
            draft.touch()
        return draft

    def clear_reg_draft(self, tournament_id: int, user_id: int) -> None:
        self._reg_drafts.pop((tournament_id, user_id), None)
