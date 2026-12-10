from __future__ import annotations


class TournamentBotError(Exception):


    def __init__(self, message: str, *, code: str = "error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class ValidationError(TournamentBotError):


    def __init__(self, message: str) -> None:
        super().__init__(message, code="validation_error")


class PermissionDeniedError(TournamentBotError):


    def __init__(self, message: str = "Недостаточно прав для выполнения этого действия.") -> None:
        super().__init__(message, code="permission_denied")


class NotFoundError(TournamentBotError):


    def __init__(self, message: str) -> None:
        super().__init__(message, code="not_found")


class InvalidStateTransitionError(TournamentBotError):


    def __init__(self, message: str) -> None:
        super().__init__(message, code="invalid_state_transition")


class ConflictError(TournamentBotError):


    def __init__(self, message: str) -> None:
        super().__init__(message, code="conflict")


class CapacityExceededError(TournamentBotError):


    def __init__(self, message: str) -> None:
        super().__init__(message, code="capacity_exceeded")


class ExternalServiceError(TournamentBotError):


    def __init__(self, message: str) -> None:
        super().__init__(message, code="external_service_error")


class GoogleSheetsError(ExternalServiceError):


    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.code = "google_sheets_error"
