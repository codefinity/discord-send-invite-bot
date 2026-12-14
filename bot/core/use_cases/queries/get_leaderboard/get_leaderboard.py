"""Features 5 and 6: every member's invitations sent and people who joined, ranked."""

from bot.core.domain.leaderboard import rank_inviters
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.ports.driving.queries.leaderboard import (
    GetLeaderboardRequest,
    GetLeaderboardUseCase,
    Leaderboard,
    LeaderboardEntry,
)


class GetLeaderboard(GetLeaderboardUseCase):
    def __init__(self, *, repository: InvitationRepository) -> None:
        self._repository = repository

    async def execute(self, request: GetLeaderboardRequest) -> Leaderboard:
        if request.offset < 0 or request.limit < 1:
            raise ValueError(f"not a part of the leaderboard: {request}")

        entries = [
            LeaderboardEntry(
                rank=ranked.rank,
                member_id=ranked.counts.member_id,
                sent=ranked.counts.sent,
                joined=ranked.counts.joined,
            )
            for ranked in rank_inviters(await self._repository.count_by_inviter(request.guild_id))
        ]
        member = next((e for e in entries if e.member_id == request.member_id), None)
        return Leaderboard(
            entries=tuple(entries[request.offset : request.offset + request.limit]),
            inviters=len(entries),
            sent=sum(entry.sent for entry in entries),
            joined=sum(entry.joined for entry in entries),
            member=member,
        )
