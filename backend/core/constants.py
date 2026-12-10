from __future__ import annotations

from enum import StrEnum


class TournamentType(StrEnum):
    SOLO = "solo"
    GROUP = "group"


class MatchFormat(StrEnum):
    BO1 = "bo1"
    BO2 = "bo2"
    BO3 = "bo3"
    BO5 = "bo5"


class BracketType(StrEnum):
    SINGLE_ELIMINATION = "single_elimination"
    DOUBLE_ELIMINATION = "double_elimination"
    GROUP_PLAYOFFS = "group_playoffs"


class SeedingMode(StrEnum):
    RANDOM = "random"
    MANUAL = "manual"
    RATING = "rating"


class TournamentStatus(StrEnum):
    DRAFT = "draft"
    REGISTRATION_SCHEDULED = "registration_scheduled"
    REGISTRATION_OPEN = "registration_open"
    REGISTRATION_CLOSED = "registration_closed"
    READY = "ready"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


ALLOWED_STATUS_TRANSITIONS: dict[TournamentStatus, frozenset[TournamentStatus]] = {
    TournamentStatus.DRAFT: frozenset(
        {
            TournamentStatus.REGISTRATION_SCHEDULED,
            TournamentStatus.REGISTRATION_OPEN,
            TournamentStatus.CANCELLED,
        }
    ),
    TournamentStatus.REGISTRATION_SCHEDULED: frozenset(
        {
            TournamentStatus.REGISTRATION_OPEN,
            TournamentStatus.DRAFT,
            TournamentStatus.CANCELLED,
        }
    ),
    TournamentStatus.REGISTRATION_OPEN: frozenset(
        {
            TournamentStatus.REGISTRATION_CLOSED,
            TournamentStatus.CANCELLED,
        }
    ),
    TournamentStatus.REGISTRATION_CLOSED: frozenset(
        {
            TournamentStatus.REGISTRATION_OPEN,
            TournamentStatus.READY,
            TournamentStatus.IN_PROGRESS,
            TournamentStatus.CANCELLED,
        }
    ),
    TournamentStatus.READY: frozenset(
        {
            TournamentStatus.REGISTRATION_OPEN,
            TournamentStatus.IN_PROGRESS,
            TournamentStatus.CANCELLED,
        }
    ),
    TournamentStatus.IN_PROGRESS: frozenset(
        {
            TournamentStatus.COMPLETED,
            TournamentStatus.CANCELLED,
        }
    ),
    TournamentStatus.COMPLETED: frozenset(),
    TournamentStatus.CANCELLED: frozenset({TournamentStatus.DRAFT}),
}


LOCKED_STRUCTURE_STATUSES: frozenset[TournamentStatus] = frozenset(
    {
        TournamentStatus.IN_PROGRESS,
        TournamentStatus.COMPLETED,
    }
)


class RegistrationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    DISQUALIFIED = "disqualified"


class InvitationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class MatchStatus(StrEnum):
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    PENDING_RESULT = "pending_result"
    COMPLETED = "completed"
    DISPUTED = "disputed"
    CANCELLED = "cancelled"


class BracketSection(StrEnum):
    WINNERS = "winners"
    LOSERS = "losers"
    GRAND_FINAL = "grand_final"
    GROUP = "group"
    PLAYOFFS = "playoffs"


class ScheduledTaskType(StrEnum):
    OPEN_REGISTRATION = "open_registration"
    CLOSE_REGISTRATION = "close_registration"
    START_TOURNAMENT = "start_tournament"
    EXPIRE_INVITATION = "expire_invitation"


class ScheduledTaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SyncTaskType(StrEnum):
    FULL_SYNC = "full_sync"
    SYNC_APPLICATIONS = "sync_applications"
    SYNC_PARTICIPANTS = "sync_participants"
    SYNC_BRACKET = "sync_bracket"


class SyncTaskStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


STATUS_LABELS: dict[TournamentStatus, str] = {
    TournamentStatus.DRAFT: "Черновик",
    TournamentStatus.REGISTRATION_SCHEDULED: "Регистрация запланирована",
    TournamentStatus.REGISTRATION_OPEN: "Приём заявок открыт",
    TournamentStatus.REGISTRATION_CLOSED: "Приём заявок закрыт",
    TournamentStatus.READY: "Готов к началу",
    TournamentStatus.IN_PROGRESS: "Идёт турнир",
    TournamentStatus.COMPLETED: "Завершён",
    TournamentStatus.CANCELLED: "Отменён",
}

REGISTRATION_STATUS_LABELS: dict[RegistrationStatus, str] = {
    RegistrationStatus.PENDING: "На рассмотрении",
    RegistrationStatus.ACCEPTED: "Принята",
    RegistrationStatus.REJECTED: "Отклонена",
    RegistrationStatus.WITHDRAWN: "Отозвана",
    RegistrationStatus.DISQUALIFIED: "Дисквалифицирована",
}

MATCH_STATUS_LABELS: dict[MatchStatus, str] = {
    MatchStatus.SCHEDULED: "Запланирован",
    MatchStatus.IN_PROGRESS: "Идёт",
    MatchStatus.PENDING_RESULT: "Ожидает подтверждения",
    MatchStatus.COMPLETED: "Завершён",
    MatchStatus.DISPUTED: "Спорный",
    MatchStatus.CANCELLED: "Отменён",
}

TOURNAMENT_TYPE_LABELS: dict[TournamentType, str] = {
    TournamentType.SOLO: "Solo (индивидуальный)",
    TournamentType.GROUP: "Group (командный)",
}

BRACKET_TYPE_LABELS: dict[BracketType, str] = {
    BracketType.SINGLE_ELIMINATION: "Single Elimination",
    BracketType.DOUBLE_ELIMINATION: "Double Elimination",
    BracketType.GROUP_PLAYOFFS: "Group + Playoffs",
}

MATCH_FORMAT_LABELS: dict[MatchFormat, str] = {
    MatchFormat.BO1: "BO1",
    MatchFormat.BO2: "BO2",
    MatchFormat.BO3: "BO3",
    MatchFormat.BO5: "BO5",
}


DEFAULT_ACCENT_COLOR = 0x2F3136
DEFAULT_PAGE_SIZE = 5
MIN_PAGE_SIZE = 1
MAX_PAGE_SIZE = 15

MIN_AGE = 10
MAX_AGE = 99
MIN_TEAM_SIZE = 2
MAX_TEAM_SIZE = 20

WIZARD_TTL_SECONDS = 1800
DEFAULT_INVITATION_EXPIRE_HOURS = 24
MAX_SYNC_RETRIES = 5


SHEET_APPLICATIONS = "Applications"
SHEET_PARTICIPANTS = "Participants"
SHEET_BRACKET = "Bracket"
