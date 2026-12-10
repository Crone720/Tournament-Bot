from __future__ import annotations

import math
import random
import string
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from core.constants import (
    BracketSection,
    BracketType,
    MatchStatus,
    SeedingMode,
    SyncTaskType,
    TournamentStatus,
)
from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.time_parser import ensure_utc
from database.models.bracket import (
    Bracket,
    BracketMatch,
    BracketRound,
    Match,
    MatchResult,
)
from database.models.participant import TournamentParticipant
from database.models.system import SpreadsheetSyncTask
from database.repositories.participant_repo import ParticipantRepository
from database.repositories.system_repo import (
    AuditLogRepository,
    BracketRepository,
    MatchRepository,
    SpreadsheetSyncRepository,
)
from database.repositories.tournament_repo import TournamentRepository
from database.session import DatabaseManager


def _next_power_of_two(n: int) -> int:
    return 1 << (n - 1).bit_length()


def _standard_seed_order(size: int) -> list[int]:


    if size == 1:
        return [1]
    order = [1, 2]
    while len(order) < size:
        next_size = len(order) * 2
        expanded: list[int] = []
        for seed in order:
            expanded.append(seed)
            expanded.append(next_size + 1 - seed)
        order = expanded
    return order


def _round_label(remaining_matches: int, *, prefix: str = "") -> str:
    p = f"{prefix} " if prefix else ""
    if remaining_matches == 1:
        return f"{p}Финал"
    if remaining_matches == 2:
        return f"{p}Полуфинал"
    if remaining_matches == 4:
        return f"{p}Четвертьфинал"
    return f"{p}Раунд (1/{remaining_matches})"


class BracketService:


    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    @staticmethod
    def _seed_participants(
        participants: list[TournamentParticipant],
        mode: SeedingMode,
        *,
        rng: random.Random | None = None,
    ) -> list[TournamentParticipant]:
        ordered = list(participants)
        if mode == SeedingMode.RATING:
            ordered.sort(key=lambda p: (-p.rating_value, p.id))
        elif mode == SeedingMode.MANUAL:
            ordered.sort(key=lambda p: (p.seed if p.seed is not None else 999999, p.id))
        else:
            (rng or random.Random()).shuffle(ordered)

        for idx, participant in enumerate(ordered, start=1):
            participant.seed = idx
        return ordered

    async def generate_bracket(
        self,
        tournament_id: int,
        actor_user_id: int,
        *,
        seeding_mode: SeedingMode | None = None,
        rng_seed: int | None = None,
    ) -> Bracket:

        async with self._db.transaction() as session:
            t_repo = TournamentRepository(session)
            p_repo = ParticipantRepository(session)
            b_repo = BracketRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            tournament = await t_repo.get_with_settings(tournament_id)
            if tournament is None:
                raise NotFoundError(f"Турнир #{tournament_id} не найден.")

            if tournament.status not in {
                TournamentStatus.REGISTRATION_CLOSED,
                TournamentStatus.READY,
                TournamentStatus.REGISTRATION_OPEN,
            }:
                raise ValidationError(
                    f"Нельзя сформировать сетку в статусе {tournament.status.value}."
                )

            participants = await p_repo.list_by_tournament(tournament_id)
            if len(participants) < 2:
                raise ValidationError(
                    "Для создания турнирной сетки необходимо минимум 2 принятых участника."
                )

            existing = await b_repo.get_active_for_tournament(tournament_id)
            if existing is not None:
                existing.is_active = False

            mode = seeding_mode or (
                tournament.settings.seeding_mode if tournament.settings else SeedingMode.RANDOM
            )
            rng = random.Random(rng_seed) if rng_seed is not None else random.Random()
            seeded = self._seed_participants(participants, mode, rng=rng)

            bracket = Bracket(
                tournament_id=tournament_id,
                bracket_type=tournament.bracket_type,
                is_active=True,
            )
            await b_repo.add(bracket)

            if tournament.bracket_type == BracketType.SINGLE_ELIMINATION:
                await self._build_single_elimination(
                    session, tournament_id, bracket, seeded, section=BracketSection.WINNERS
                )
            elif tournament.bracket_type == BracketType.DOUBLE_ELIMINATION:
                await self._build_double_elimination(session, tournament_id, bracket, seeded)
            elif tournament.bracket_type == BracketType.GROUP_PLAYOFFS:
                group_count = tournament.settings.group_count if tournament.settings else 2
                await self._build_group_stage(
                    session, tournament_id, bracket, seeded, desired_groups=group_count
                )

            tournament.status = TournamentStatus.IN_PROGRESS

            await audit.log(
                guild_id=tournament.guild_id,
                tournament_id=tournament_id,
                actor_user_id=actor_user_id,
                action="bracket.generated",
                new_value={
                    "bracket_id": bracket.id,
                    "bracket_type": tournament.bracket_type.value,
                    "participants_count": len(seeded),
                    "seeding_mode": mode.value,
                },
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=tournament_id,
                    task_type=SyncTaskType.FULL_SYNC,
                )
            )
            loaded = await b_repo.get_active_for_tournament(tournament_id)
            assert loaded is not None
            return loaded

    async def _build_single_elimination(
        self,
        session: AsyncSession,
        tournament_id: int,
        bracket: Bracket,
        seeded: list[TournamentParticipant],
        *,
        section: BracketSection = BracketSection.WINNERS,
        round_offset: int = 0,
        prefix: str = "",
    ) -> list[list[tuple[Match, BracketMatch]]]:

        n = len(seeded)
        size = _next_power_of_two(n)
        num_rounds = int(math.log2(size))
        seed_positions = _standard_seed_order(size)


        slots: list[TournamentParticipant | None] = [
            seeded[pos - 1] if pos <= n else None for pos in seed_positions
        ]

        rounds_grid: list[list[tuple[Match, BracketMatch]]] = []
        match_counter = 1


        for r_idx in range(num_rounds):
            matches_in_round = size >> (r_idx + 1)
            r_num = round_offset + r_idx + 1
            b_round = BracketRound(
                bracket_id=bracket.id,
                section=section,
                round_number=r_num,
                name=_round_label(matches_in_round, prefix=prefix),
            )
            session.add(b_round)
            await session.flush()

            round_entries: list[tuple[Match, BracketMatch]] = []
            for pos in range(matches_in_round):
                p1 = slots[pos * 2] if r_idx == 0 else None
                p2 = slots[pos * 2 + 1] if r_idx == 0 else None

                match = Match(
                    tournament_id=tournament_id,
                    round_number=r_num,
                    match_number=match_counter,
                    section=section,
                    participant1_id=p1.id if p1 else None,
                    participant2_id=p2.id if p2 else None,
                    status=MatchStatus.SCHEDULED,
                )
                session.add(match)
                await session.flush()

                bm = BracketMatch(
                    bracket_id=bracket.id,
                    round_id=b_round.id,
                    match_id=match.id,
                    position=pos + 1,
                )
                session.add(bm)
                await session.flush()

                round_entries.append((match, bm))
                match_counter += 1

            rounds_grid.append(round_entries)


        for r_idx in range(num_rounds - 1):
            curr_round = rounds_grid[r_idx]
            next_round = rounds_grid[r_idx + 1]
            for pos, (_, bm) in enumerate(curr_round):
                target_match, _ = next_round[pos // 2]
                bm.next_winner_match_id = target_match.id
                bm.next_winner_slot = 1 if pos % 2 == 0 else 2

        await session.flush()


        for match, bm in rounds_grid[0]:
            if (match.participant1_id is None) ^ (match.participant2_id is None):
                winner_id = match.participant1_id or match.participant2_id
                match.is_bye = True
                match.winner_id = winner_id
                match.status = MatchStatus.COMPLETED
                match.completed_at = datetime.now(UTC)
                if bm.next_winner_match_id is not None and winner_id is not None:
                    await self._place_participant(
                        session, bm.next_winner_match_id, bm.next_winner_slot or 1, winner_id
                    )

        await session.flush()
        return rounds_grid

    async def _build_double_elimination(
        self,
        session: AsyncSession,
        tournament_id: int,
        bracket: Bracket,
        seeded: list[TournamentParticipant],
    ) -> None:

        n = len(seeded)
        size = _next_power_of_two(n)
        wb_rounds = int(math.log2(size))


        wb_grid = await self._build_single_elimination(
            session,
            tournament_id,
            bracket,
            seeded,
            section=BracketSection.WINNERS,
            prefix="Верхняя сетка —",
        )
        wb_final_match, wb_final_bm = wb_grid[-1][0]


        if size == 2:
            gf_round = BracketRound(
                bracket_id=bracket.id,
                section=BracketSection.GRAND_FINAL,
                round_number=1,
                name="Гранд-финал",
            )
            session.add(gf_round)
            await session.flush()

            gf_match = Match(
                tournament_id=tournament_id,
                round_number=1,
                match_number=2,
                section=BracketSection.GRAND_FINAL,
                status=MatchStatus.SCHEDULED,
            )
            session.add(gf_match)
            await session.flush()

            gf_bm = BracketMatch(
                bracket_id=bracket.id,
                round_id=gf_round.id,
                match_id=gf_match.id,
                position=1,
            )
            session.add(gf_bm)
            wb_final_bm.next_winner_match_id = gf_match.id
            wb_final_bm.next_winner_slot = 1
            wb_final_bm.next_loser_match_id = gf_match.id
            wb_final_bm.next_loser_slot = 2
            await session.flush()
            return


        lb_round_count = 2 * (wb_rounds - 1)
        lb_grid: list[list[tuple[Match, BracketMatch]]] = []
        match_counter = sum(len(r) for r in wb_grid) + 1

        for lb_idx in range(lb_round_count):

            matches_in_lb_round = size >> ((lb_idx // 2) + 2)
            lb_round = BracketRound(
                bracket_id=bracket.id,
                section=BracketSection.LOSERS,
                round_number=lb_idx + 1,
                name=f"Нижняя сетка — Раунд {lb_idx + 1}",
            )
            session.add(lb_round)
            await session.flush()

            entries: list[tuple[Match, BracketMatch]] = []
            for pos in range(matches_in_lb_round):
                m = Match(
                    tournament_id=tournament_id,
                    round_number=lb_idx + 1,
                    match_number=match_counter,
                    section=BracketSection.LOSERS,
                    status=MatchStatus.SCHEDULED,
                )
                session.add(m)
                await session.flush()

                bm = BracketMatch(
                    bracket_id=bracket.id,
                    round_id=lb_round.id,
                    match_id=m.id,
                    position=pos + 1,
                )
                session.add(bm)
                await session.flush()
                entries.append((m, bm))
                match_counter += 1
            lb_grid.append(entries)


        for lb_idx in range(lb_round_count - 1):
            curr = lb_grid[lb_idx]
            nxt = lb_grid[lb_idx + 1]
            if len(curr) == len(nxt):

                for pos, (_, bm) in enumerate(curr):
                    target_m, _ = nxt[pos]
                    bm.next_winner_match_id = target_m.id
                    bm.next_winner_slot = 1
            else:

                for pos, (_, bm) in enumerate(curr):
                    target_m, _ = nxt[pos // 2]
                    bm.next_winner_match_id = target_m.id
                    bm.next_winner_slot = 1 if pos % 2 == 0 else 2


        for pos, (_, wb_bm) in enumerate(wb_grid[0]):
            target_m, _ = lb_grid[0][pos // 2]
            wb_bm.next_loser_match_id = target_m.id
            wb_bm.next_loser_slot = 1 if pos % 2 == 0 else 2


        for r_idx in range(1, wb_rounds):
            target_lb_idx = 2 * r_idx - 1
            lb_targets = lb_grid[target_lb_idx]
            wb_matches = wb_grid[r_idx]
            for pos, (_, wb_bm) in enumerate(wb_matches):

                target_pos = (len(lb_targets) - 1 - pos) if r_idx % 2 == 1 else pos
                target_m, _ = lb_targets[target_pos]
                wb_bm.next_loser_match_id = target_m.id
                wb_bm.next_loser_slot = 2


        gf_round = BracketRound(
            bracket_id=bracket.id,
            section=BracketSection.GRAND_FINAL,
            round_number=1,
            name="Гранд-финал",
        )
        session.add(gf_round)
        await session.flush()

        gf_match = Match(
            tournament_id=tournament_id,
            round_number=1,
            match_number=match_counter,
            section=BracketSection.GRAND_FINAL,
            status=MatchStatus.SCHEDULED,
        )
        session.add(gf_match)
        await session.flush()

        gf_bm = BracketMatch(
            bracket_id=bracket.id,
            round_id=gf_round.id,
            match_id=gf_match.id,
            position=1,
        )
        session.add(gf_bm)

        wb_final_bm.next_winner_match_id = gf_match.id
        wb_final_bm.next_winner_slot = 1

        _, lb_final_bm = lb_grid[-1][0]
        lb_final_bm.next_winner_match_id = gf_match.id
        lb_final_bm.next_winner_slot = 2

        await session.flush()
        await self._resolve_lb_byes(session, bracket.id)

    async def _resolve_lb_byes(self, session: AsyncSession, bracket_id: int) -> None:

        res = await session.execute(
            select(BracketMatch, Match)
            .join(Match, BracketMatch.match_id == Match.id)
            .where(BracketMatch.bracket_id == bracket_id)
        )
        rows = list(res.all())
        if not rows:
            return

        bm_by_match: dict[int, BracketMatch] = {m.id: bm for bm, m in rows}
        match_by_id: dict[int, Match] = {m.id: m for _, m in rows}
        feeders: dict[int, list[int]] = {}
        for bm, m in rows:
            if bm.next_winner_match_id is not None:
                feeders.setdefault(bm.next_winner_match_id, []).append(m.id)
            if bm.next_loser_match_id is not None:
                feeders.setdefault(bm.next_loser_match_id, []).append(m.id)

        changed = True
        while changed:
            changed = False
            for m_id, m in match_by_id.items():
                if m.section != BracketSection.LOSERS or m.status == MatchStatus.COMPLETED:
                    continue
                if m.participant1_id is not None and m.participant2_id is not None:
                    continue
                in_ids = feeders.get(m_id, [])
                if not in_ids:
                    continue
                if not all(match_by_id[fid].status == MatchStatus.COMPLETED for fid in in_ids):
                    continue

                solo = m.participant1_id or m.participant2_id
                m.is_bye = True
                m.winner_id = solo
                m.status = MatchStatus.COMPLETED
                m.completed_at = datetime.now(UTC)
                bm = bm_by_match[m_id]
                if solo is not None and bm.next_winner_match_id is not None:
                    await self._place_participant(
                        session, bm.next_winner_match_id, bm.next_winner_slot or 1, solo
                    )
                changed = True
            if changed:
                await session.flush()

    async def _build_group_stage(
        self,
        session: AsyncSession,
        tournament_id: int,
        bracket: Bracket,
        seeded: list[TournamentParticipant],
        *,
        desired_groups: int = 2,
    ) -> None:

        n = len(seeded)

        group_count = max(1, min(desired_groups, n // 2))
        labels = list(string.ascii_uppercase[:group_count])
        groups: dict[str, list[TournamentParticipant]] = {lbl: [] for lbl in labels}


        for idx, participant in enumerate(seeded):
            cycle = idx // group_count
            pos = idx % group_count
            if cycle % 2 == 1:
                pos = group_count - 1 - pos
            label = labels[pos]
            participant.group_label = label
            participant.points = 0
            participant.wins = 0
            participant.losses = 0
            groups[label].append(participant)

        match_counter = 1
        for label, members in groups.items():
            b_round = BracketRound(
                bracket_id=bracket.id,
                section=BracketSection.GROUP,
                round_number=1,
                name=f"Группа {label}",
                group_label=label,
            )
            session.add(b_round)
            await session.flush()

            position = 1
            for i in range(len(members)):
                for j in range(i + 1, len(members)):
                    m = Match(
                        tournament_id=tournament_id,
                        round_number=1,
                        match_number=match_counter,
                        section=BracketSection.GROUP,
                        group_label=label,
                        participant1_id=members[i].id,
                        participant2_id=members[j].id,
                        status=MatchStatus.SCHEDULED,
                    )
                    session.add(m)
                    await session.flush()

                    bm = BracketMatch(
                        bracket_id=bracket.id,
                        round_id=b_round.id,
                        match_id=m.id,
                        position=position,
                    )
                    session.add(bm)
                    match_counter += 1
                    position += 1

        await session.flush()

    async def _maybe_generate_playoffs(
        self,
        session: AsyncSession,
        tournament_id: int,
        bracket: Bracket,
    ) -> bool:

        t_repo = TournamentRepository(session)
        m_repo = MatchRepository(session)
        p_repo = ParticipantRepository(session)

        all_matches = await m_repo.list_by_tournament(tournament_id)
        group_matches = [m for m in all_matches if m.section == BracketSection.GROUP]
        playoff_matches = [m for m in all_matches if m.section == BracketSection.PLAYOFFS]

        if not group_matches or playoff_matches:
            return False

        if any(m.status != MatchStatus.COMPLETED for m in group_matches):
            return False

        tournament = await t_repo.get_with_settings(tournament_id)
        advancers_per_group = (
            tournament.settings.playoff_advancers_per_group
            if tournament and tournament.settings
            else 2
        )

        participants = await p_repo.list_by_tournament(tournament_id)
        by_group: dict[str, list[TournamentParticipant]] = {}
        for p in participants:
            if p.group_label:
                by_group.setdefault(p.group_label, []).append(p)

        qualifiers: list[TournamentParticipant] = []
        for label in sorted(by_group.keys()):
            standings = sorted(
                by_group[label],
                key=lambda p: (-p.points, -p.wins, p.losses, p.seed or 999999),
            )
            take = max(1, min(advancers_per_group, len(standings)))
            qualifiers.extend(standings[:take])

        if len(qualifiers) < 2:
            return False

        await self._build_single_elimination(
            session,
            tournament_id,
            bracket,
            qualifiers,
            section=BracketSection.PLAYOFFS,
            round_offset=1,
            prefix="Плей-офф —",
        )
        return True

    @staticmethod
    async def _place_participant(
        session: AsyncSession, match_id: int, slot: int, participant_id: int
    ) -> None:
        target = await session.get(Match, match_id)
        if target is None:
            return
        if slot == 1:
            target.participant1_id = participant_id
        else:
            target.participant2_id = participant_id

    async def start_match(self, match_id: int, actor_user_id: int) -> Match:

        async with self._db.transaction() as session:
            m_repo = MatchRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)

            match = await m_repo.get_full(match_id)
            if match is None:
                raise NotFoundError(f"Матч #{match_id} не найден.")
            if match.participant1_id is None or match.participant2_id is None:
                raise ValidationError("Оба участника матча ещё не определены.")
            if match.status in {MatchStatus.COMPLETED, MatchStatus.CANCELLED}:
                raise ValidationError("Нельзя запустить завершённый или отменённый матч.")

            for pid in (match.participant1_id, match.participant2_id):
                if await m_repo.has_active_match(
                    match.tournament_id, pid, exclude_match_id=match.id
                ):
                    raise ConflictError(
                        "Один из участников уже играет другой активный матч в этом турнире."
                    )

            old_status = match.status.value
            match.status = MatchStatus.IN_PROGRESS
            match.is_paused = False
            match.started_at = match.started_at or datetime.now(UTC)

            tournament = await t_repo.get_with_settings(match.tournament_id)
            await audit.log(
                guild_id=tournament.guild_id if tournament else None,
                tournament_id=match.tournament_id,
                actor_user_id=actor_user_id,
                action="match.started",
                old_value={"match_id": match.id, "status": old_status},
                new_value={"match_id": match.id, "status": MatchStatus.IN_PROGRESS.value},
            )
            await SpreadsheetSyncRepository(session).add(
                SpreadsheetSyncTask(
                    tournament_id=match.tournament_id,
                    task_type=SyncTaskType.SYNC_BRACKET,
                )
            )
            return match

    async def report_result(
        self,
        match_id: int,
        actor_user_id: int,
        score_p1: int,
        score_p2: int,
        *,
        confirm: bool = True,
        comment: str | None = None,
    ) -> Match:

        if score_p1 < 0 or score_p2 < 0:
            raise ValidationError("Счёт не может быть отрицательным.")
        if score_p1 == score_p2:
            raise ValidationError("Ничья не допускается — определите победителя матча.")

        async with self._db.transaction() as session:
            m_repo = MatchRepository(session)
            b_repo = BracketRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            match = await m_repo.get_full(match_id)
            if match is None:
                raise NotFoundError(f"Матч #{match_id} не найден.")
            if match.participant1_id is None or match.participant2_id is None:
                raise ValidationError("Нельзя внести результат: участники матча ещё не определены.")
            if match.status == MatchStatus.CANCELLED:
                raise ValidationError("Нельзя внести результат в отменённый матч.")

            winner_id = match.participant1_id if score_p1 > score_p2 else match.participant2_id
            loser_id = match.participant2_id if score_p1 > score_p2 else match.participant1_id

            old_snapshot = {
                "score_p1": match.score_p1,
                "score_p2": match.score_p2,
                "winner_id": match.winner_id,
                "status": match.status.value,
            }

            result_record = MatchResult(
                match_id=match.id,
                reported_by_user_id=actor_user_id,
                confirmed_by_user_id=actor_user_id if confirm else None,
                winner_id=winner_id,
                score_p1=score_p1,
                score_p2=score_p2,
                is_confirmed=confirm,
                comment=comment,
            )
            await m_repo.add_result(result_record)

            match.score_p1 = score_p1
            match.score_p2 = score_p2
            match.winner_id = winner_id
            match.loser_id = loser_id

            if not confirm:
                match.status = MatchStatus.PENDING_RESULT
            else:
                match.status = MatchStatus.COMPLETED
                match.is_paused = False
                match.completed_at = datetime.now(UTC)
                await self._advance_after_completion(session, match, winner_id, loser_id)

            tournament = await t_repo.get_with_settings(match.tournament_id)
            await audit.log(
                guild_id=tournament.guild_id if tournament else None,
                tournament_id=match.tournament_id,
                actor_user_id=actor_user_id,
                action="match.result_confirmed" if confirm else "match.result_reported",
                old_value=old_snapshot,
                new_value={
                    "match_id": match.id,
                    "score_p1": score_p1,
                    "score_p2": score_p2,
                    "winner_id": winner_id,
                    "status": match.status.value,
                    "comment": comment,
                },
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=match.tournament_id,
                    task_type=SyncTaskType.SYNC_BRACKET,
                )
            )


            bracket = await b_repo.get_active_for_tournament(match.tournament_id)
            if (
                bracket
                and bracket.winner_participant_id
                and tournament
                and tournament.status == TournamentStatus.IN_PROGRESS
            ):
                tournament.status = TournamentStatus.COMPLETED
                tournament.completed_at = datetime.now(UTC)

            updated = await m_repo.get_full(match.id)
            assert updated is not None
            return updated

    async def update_live_score(
        self,
        match_id: int,
        actor_user_id: int,
        score_p1: int,
        score_p2: int,
    ) -> Match:

        if score_p1 < 0 or score_p2 < 0:
            raise ValidationError("Счёт не может быть отрицательным.")

        async with self._db.transaction() as session:
            m_repo = MatchRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            sync_repo = SpreadsheetSyncRepository(session)

            match = await m_repo.get_full(match_id)
            if match is None:
                raise NotFoundError(f"Матч #{match_id} не найден.")
            if match.status in {MatchStatus.COMPLETED, MatchStatus.CANCELLED}:
                raise ValidationError("Нельзя менять промежуточный счёт завершённого матча.")

            old_snapshot = {"score_p1": match.score_p1, "score_p2": match.score_p2}
            match.score_p1 = score_p1
            match.score_p2 = score_p2
            if match.status == MatchStatus.SCHEDULED:
                match.status = MatchStatus.IN_PROGRESS
                match.started_at = match.started_at or datetime.now(UTC)

            tournament = await t_repo.get_with_settings(match.tournament_id)
            await audit.log(
                guild_id=tournament.guild_id if tournament else None,
                tournament_id=match.tournament_id,
                actor_user_id=actor_user_id,
                action="match.live_score_updated",
                old_value=old_snapshot,
                new_value={"match_id": match.id, "score_p1": score_p1, "score_p2": score_p2},
            )
            await sync_repo.add(
                SpreadsheetSyncTask(
                    tournament_id=match.tournament_id,
                    task_type=SyncTaskType.SYNC_BRACKET,
                )
            )
            updated = await m_repo.get_full(match.id)
            assert updated is not None
            return updated

    async def _advance_after_completion(
        self,
        session: AsyncSession,
        match: Match,
        winner_id: int,
        loser_id: int,
    ) -> None:

        b_repo = BracketRepository(session)
        bracket = await b_repo.get_active_for_tournament(match.tournament_id)
        if bracket is None:
            return


        if match.section == BracketSection.GROUP:
            winner_p = await session.get(TournamentParticipant, winner_id)
            loser_p = await session.get(TournamentParticipant, loser_id)
            if winner_p is not None:
                winner_p.wins += 1
                winner_p.points += 3
            if loser_p is not None:
                loser_p.losses += 1
            await session.flush()
            await self._maybe_generate_playoffs(session, match.tournament_id, bracket)
            return

        bm = match.bracket_match
        if bm is None:
            return


        if bm.next_winner_match_id is not None:
            await self._place_participant(
                session, bm.next_winner_match_id, bm.next_winner_slot or 1, winner_id
            )

            await session.flush()


        if bm.next_loser_match_id is not None:
            await self._place_participant(
                session, bm.next_loser_match_id, bm.next_loser_slot or 1, loser_id
            )
            await session.flush()

        if bracket.bracket_type == BracketType.DOUBLE_ELIMINATION:
            await self._resolve_lb_byes(session, bracket.id)


        if bm.next_winner_match_id is None:
            if match.section == BracketSection.GRAND_FINAL:


                if match.round_number == 1 and winner_id == match.participant2_id:
                    reset_round = BracketRound(
                        bracket_id=bracket.id,
                        section=BracketSection.GRAND_FINAL,
                        round_number=2,
                        name="Гранд-финал (Bracket Reset)",
                    )
                    session.add(reset_round)
                    await session.flush()

                    reset_match = Match(
                        tournament_id=match.tournament_id,
                        round_number=2,
                        match_number=match.match_number + 1,
                        section=BracketSection.GRAND_FINAL,
                        participant1_id=match.participant1_id,
                        participant2_id=match.participant2_id,
                        status=MatchStatus.SCHEDULED,
                    )
                    session.add(reset_match)
                    await session.flush()

                    reset_bm = BracketMatch(
                        bracket_id=bracket.id,
                        round_id=reset_round.id,
                        match_id=reset_match.id,
                        position=1,
                    )
                    session.add(reset_bm)
                    bm.next_winner_match_id = reset_match.id
                    bm.next_winner_slot = 1
                    await session.flush()
                    return

                bracket.winner_participant_id = winner_id
                bracket.runner_up_participant_id = loser_id
                await session.flush()
            elif match.section in {BracketSection.WINNERS, BracketSection.PLAYOFFS}:
                bracket.winner_participant_id = winner_id
                bracket.runner_up_participant_id = loser_id
                await session.flush()

    async def pause_match(self, match_id: int, actor_user_id: int, *, paused: bool = True) -> Match:
        async with self._db.transaction() as session:
            m_repo = MatchRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            match = await m_repo.get_full(match_id)
            if match is None:
                raise NotFoundError(f"Матч #{match_id} не найден.")
            if match.status in {MatchStatus.COMPLETED, MatchStatus.CANCELLED}:
                raise ValidationError("Нельзя поставить на паузу завершённый или отменённый матч.")
            match.is_paused = paused
            tournament = await t_repo.get_with_settings(match.tournament_id)
            await audit.log(
                guild_id=tournament.guild_id if tournament else None,
                tournament_id=match.tournament_id,
                actor_user_id=actor_user_id,
                action="match.paused" if paused else "match.resumed",
                new_value={"match_id": match.id, "is_paused": paused},
            )
            await SpreadsheetSyncRepository(session).add(
                SpreadsheetSyncTask(
                    tournament_id=match.tournament_id,
                    task_type=SyncTaskType.SYNC_BRACKET,
                )
            )
            return match

    async def reschedule_match(
        self, match_id: int, actor_user_id: int, new_time: datetime
    ) -> Match:
        utc_time = ensure_utc(new_time)
        async with self._db.transaction() as session:
            m_repo = MatchRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            match = await m_repo.get_full(match_id)
            if match is None:
                raise NotFoundError(f"Матч #{match_id} не найден.")
            old_time = match.scheduled_at.isoformat() if match.scheduled_at else None
            match.scheduled_at = utc_time
            tournament = await t_repo.get_with_settings(match.tournament_id)
            await audit.log(
                guild_id=tournament.guild_id if tournament else None,
                tournament_id=match.tournament_id,
                actor_user_id=actor_user_id,
                action="match.rescheduled",
                old_value={"match_id": match.id, "scheduled_at": old_time},
                new_value={"match_id": match.id, "scheduled_at": utc_time.isoformat()},
            )
            await SpreadsheetSyncRepository(session).add(
                SpreadsheetSyncTask(
                    tournament_id=match.tournament_id,
                    task_type=SyncTaskType.SYNC_BRACKET,
                )
            )
            return match

    async def mark_disputed(self, match_id: int, actor_user_id: int, *, reason: str) -> Match:
        async with self._db.transaction() as session:
            m_repo = MatchRepository(session)
            t_repo = TournamentRepository(session)
            audit = AuditLogRepository(session)
            match = await m_repo.get_full(match_id)
            if match is None:
                raise NotFoundError(f"Матч #{match_id} не найден.")
            old_status = match.status.value
            match.status = MatchStatus.DISPUTED
            match.notes = reason
            tournament = await t_repo.get_with_settings(match.tournament_id)
            await audit.log(
                guild_id=tournament.guild_id if tournament else None,
                tournament_id=match.tournament_id,
                actor_user_id=actor_user_id,
                action="match.disputed",
                old_value={"match_id": match.id, "status": old_status},
                new_value={
                    "match_id": match.id,
                    "status": MatchStatus.DISPUTED.value,
                    "reason": reason,
                },
            )
            await SpreadsheetSyncRepository(session).add(
                SpreadsheetSyncTask(
                    tournament_id=match.tournament_id,
                    task_type=SyncTaskType.SYNC_BRACKET,
                )
            )
            return match

    async def get_tournament_winners(self, tournament_id: int) -> list[tuple[int, str]]:

        async with self._db.session() as session:
            t_repo = TournamentRepository(session)
            b_repo = BracketRepository(session)
            p_repo = ParticipantRepository(session)
            m_repo = MatchRepository(session)

            tournament = await t_repo.get_with_settings(tournament_id)
            if tournament is None:
                return []
            limit = tournament.settings.winners_count if tournament.settings else 1
            bracket = await b_repo.get_active_for_tournament(tournament_id)
            if bracket is None or bracket.winner_participant_id is None:
                return []

            participants = await p_repo.list_by_tournament(tournament_id, include_disqualified=True)
            p_map = {p.id: p for p in participants}

            ordered_ids: list[int] = []
            if bracket.winner_participant_id in p_map:
                ordered_ids.append(bracket.winner_participant_id)
            if (
                bracket.runner_up_participant_id
                and bracket.runner_up_participant_id in p_map
                and bracket.runner_up_participant_id not in ordered_ids
            ):
                ordered_ids.append(bracket.runner_up_participant_id)

            if len(ordered_ids) < limit:
                matches = await m_repo.list_by_tournament(tournament_id)

                elim_rank: dict[int, tuple[int, int, int]] = {}
                section_weight = {
                    BracketSection.GRAND_FINAL: 4,
                    BracketSection.PLAYOFFS: 3,
                    BracketSection.LOSERS: 2,
                    BracketSection.WINNERS: 2,
                    BracketSection.GROUP: 1,
                }
                for m in matches:
                    if m.status == MatchStatus.COMPLETED and m.loser_id and m.loser_id not in ordered_ids:
                        rank_tuple = (
                            section_weight.get(m.section, 0),
                            m.round_number,
                            m.match_number,
                        )
                        prev = elim_rank.get(m.loser_id)
                        if prev is None or rank_tuple > prev:
                            elim_rank[m.loser_id] = rank_tuple

                remaining = sorted(
                    elim_rank.keys(),
                    key=lambda pid: (
                        elim_rank[pid],
                        p_map[pid].points if pid in p_map else 0,
                        -(p_map[pid].seed or 999999) if pid in p_map else 0,
                    ),
                    reverse=True,
                )
                for pid in remaining:
                    if pid in p_map and pid not in ordered_ids:
                        ordered_ids.append(pid)
                    if len(ordered_ids) >= limit:
                        break

            def _format_winner(pid: int) -> str:
                p = p_map[pid]
                if p.team is not None and p.team.members:
                    tags = ", ".join(f"<@{m.user_id}>" for m in p.team.members)
                    return f"{p.display_name} ({tags})"
                if p.user_id is not None:
                    return f"<@{p.user_id}>"
                if p.registration is not None:
                    return f"<@{p.registration.user_id}>"
                return p.display_name

            return [
                (idx, _format_winner(pid))
                for idx, pid in enumerate(ordered_ids[:limit], start=1)
            ]

    async def get_active_bracket(self, tournament_id: int) -> Bracket | None:
        async with self._db.session() as session:
            return await BracketRepository(session).get_active_for_tournament(tournament_id)

    async def list_matches(
        self, tournament_id: int, *, status: MatchStatus | None = None
    ) -> list[Match]:
        async with self._db.session() as session:
            return await MatchRepository(session).list_by_tournament(tournament_id, status=status)

    async def get_match(self, match_id: int) -> Match:
        async with self._db.session() as session:
            match = await MatchRepository(session).get_full(match_id)
            if match is None:
                raise NotFoundError(f"Матч #{match_id} не найден.")
            return match
