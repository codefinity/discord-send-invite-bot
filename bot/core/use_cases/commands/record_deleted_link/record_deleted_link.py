"""Cancel a waiting invitation whose link was deleted in Discord, for example by an admin."""

from collections.abc import Callable
from datetime import datetime

from bot.core.domain.invitation import InvitationStatus, utc_now
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.ports.driving.commands.housekeeping import RecordDeletedLinkUseCase


class RecordDeletedLink(RecordDeletedLinkUseCase):
    def __init__(
        self, *, repository: InvitationRepository, clock: Callable[[], datetime] = utc_now
    ) -> None:
        self._repository = repository
        self._clock = clock

    async def execute(self, code: str) -> bool:
        invitation = await self._repository.get(code)
        if invitation is None:
            return False  # Not a link the bot made.
        now = self._clock()
        # The bot deletes a link itself once someone joins with it, and Discord
        # removes links that expire: neither cancels the invitation.
        if invitation.status_at(now) is not InvitationStatus.WAITING:
            return False
        return await self._repository.mark_cancelled(code, at=now)
