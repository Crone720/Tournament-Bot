from __future__ import annotations

from dataclasses import dataclass

from core.config import Settings
from database.session import DatabaseManager
from integrations.google_sheets.client import GoogleSheetsClient
from services.bracket_service import BracketService
from services.guild_service import GuildService
from services.invitation_service import InvitationService
from services.registration_service import RegistrationService
from services.schedule_service import ScheduleService
from services.spreadsheet_service import SpreadsheetService
from services.team_service import TeamService
from services.tournament_service import TournamentService


@dataclass(slots=True)
class ServiceContainer:


    settings: Settings
    db: DatabaseManager
    sheets_client: GoogleSheetsClient
    guilds: GuildService
    tournaments: TournamentService
    registrations: RegistrationService
    teams: TeamService
    invitations: InvitationService
    brackets: BracketService
    scheduler: ScheduleService
    spreadsheets: SpreadsheetService

    @classmethod
    def build(cls, settings: Settings) -> ServiceContainer:
        db = DatabaseManager(settings)
        sheets_client = GoogleSheetsClient(
            service_account_file=settings.google_service_account_file,
            default_spreadsheet_id=settings.google_spreadsheet_id,
        )
        guilds = GuildService(db)
        tournaments = TournamentService(db)
        registrations = RegistrationService(db)
        teams = TeamService(db)
        invitations = InvitationService(db)
        brackets = BracketService(db)
        scheduler = ScheduleService(db, tournaments, invitations)
        spreadsheets = SpreadsheetService(db, sheets_client)

        return cls(
            settings=settings,
            db=db,
            sheets_client=sheets_client,
            guilds=guilds,
            tournaments=tournaments,
            registrations=registrations,
            teams=teams,
            invitations=invitations,
            brackets=brackets,
            scheduler=scheduler,
            spreadsheets=spreadsheets,
        )

    async def close(self) -> None:
        await self.db.close()
