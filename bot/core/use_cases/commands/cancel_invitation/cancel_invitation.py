"""Feature 4: a member cancels an invitation they sent, from My invitations."""

from collections.abc import Callable
from datetime import datetime

from bot.core.domain.errors import InvitationNotFound, InvitationNotWaiting, NotYourInvitation
from bot.core.domain.invitation import InvitationStatus, utc_now
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.ports.driven.invite_platform import InvitePlatform
from bot.core.ports.driving.commands.invitations import (
    CancelInvitationRequest,
    CancelInvitationUseCase,
)


class CancelInvitation(CancelInvitationUseCase):
    def __init__(
        self,
        *,
        platform: InvitePlatform,
        repository: InvitationRepository,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._platform = platform
        self._repository = repository
        self._clock = clock

    async def execute(self, request: CancelInvitationRequest) -> None:
        invitation = await self._repository.get(request.code)
        if invitation is None:
            raise InvitationNotFound
        # Every member sees their own list only, but the check belongs here:
        # the UI is not the only way a request could arrive.
        if invitation.inviter_id != request.actor_id:
            raise NotYourInvitation
        now = self._clock()
        status = invitation.status_at(now)
        if status is not InvitationStatus.WAITING:
            raise InvitationNotWaiting(status)

        # Delete the link first, so that an invitation is never recorded as
        # cancelled while its link still works.
        await self._platform.delete_link(invitation.code)
        if await self._repository.mark_cancelled(invitation.code, at=now):
            return

        # It stopped waiting in the meantime. Deleting the link may already have
        # been recorded as a cancellation (RecordDeletedLink), which is what the
        # member asked for; but someone may have joined with it just before.
        current = await self._repository.get(invitation.code)
        if current is not None and current.status is not InvitationStatus.CANCELLED:
            raise InvitationNotWaiting(current.status_at(now))
