"""Features 4 and 6: the invitations a member has sent, to whom, and who joined with them."""

from collections import Counter
from collections.abc import Callable
from datetime import datetime

from bot.core.domain.invitation import InvitationStatus, utc_now
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.ports.driving.queries.invitations import (
    InvitationSummary,
    ListMyInvitationsRequest,
    ListMyInvitationsUseCase,
    MyInvitations,
)


class ListMyInvitations(ListMyInvitationsUseCase):
    def __init__(
        self, *, repository: InvitationRepository, clock: Callable[[], datetime] = utc_now
    ) -> None:
        self._repository = repository
        self._clock = clock

    async def execute(self, request: ListMyInvitationsRequest) -> MyInvitations:
        now = self._clock()
        summaries = [
            InvitationSummary(
                code=invitation.code,
                invitee_name=invitation.invitee_name,
                status=invitation.status_at(now),
                sent_at=invitation.created_at,
                expires_at=invitation.expires_at,
                joined_member_id=invitation.joined_member_id,
                closed_at=invitation.closed_at,
            )
            for invitation in await self._repository.list_sent_by(request.guild_id, request.member_id)
        ]
        counts = Counter(summary.status for summary in summaries)
        return MyInvitations(
            sent=sum(count for status, count in counts.items() if status.counts_as_sent),
            joined=counts[InvitationStatus.JOINED],
            waiting=counts[InvitationStatus.WAITING],
            expired=counts[InvitationStatus.EXPIRED],
            cancelled=counts[InvitationStatus.CANCELLED],
            recent=tuple(summaries[: request.recent_limit]),
            cancellable=tuple(s for s in summaries if s.status is InvitationStatus.WAITING),
        )
