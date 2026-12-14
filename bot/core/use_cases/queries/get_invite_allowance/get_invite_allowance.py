"""Feature 2: whether a member may send an invitation, asked before the popup opens."""

from collections.abc import Callable
from datetime import datetime

from bot.core.domain.invitation import MAX_WAITING_INVITATIONS, utc_now
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.ports.driving.queries.invitations import (
    GetInviteAllowanceRequest,
    GetInviteAllowanceUseCase,
    InviteAllowance,
)
from bot.core.use_cases.invite_rules import require_invite_channel, require_room_for_invitation


class GetInviteAllowance(GetInviteAllowanceUseCase):
    def __init__(
        self,
        *,
        repository: InvitationRepository,
        invite_channel_id: int,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._repository = repository
        self._invite_channel_id = invite_channel_id
        self._clock = clock

    async def execute(self, request: GetInviteAllowanceRequest) -> InviteAllowance:
        # The same checks as SendInvitation, so the popup is never opened only
        # for the invitation to be refused.
        require_invite_channel(request.channel_id, self._invite_channel_id)
        waiting = await require_room_for_invitation(
            self._repository, guild_id=request.guild_id, member_id=request.member_id, now=self._clock()
        )
        return InviteAllowance(waiting=waiting, limit=MAX_WAITING_INVITATIONS)
