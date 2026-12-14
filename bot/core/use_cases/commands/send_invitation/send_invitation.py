"""Feature 2: a member sends an invitation, a personal invite link for one person."""

from collections.abc import Callable
from datetime import datetime

from bot.core.domain.invitation import INVITATION_LIFETIME, Invitation, clean_invitee_name, utc_now
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.ports.driven.invite_platform import InvitePlatform
from bot.core.ports.driving.commands.invitations import (
    SendInvitationRequest,
    SendInvitationUseCase,
    SentInvitation,
)
from bot.core.use_cases.invite_rules import require_invite_channel, require_room_for_invitation


class SendInvitation(SendInvitationUseCase):
    def __init__(
        self,
        *,
        platform: InvitePlatform,
        repository: InvitationRepository,
        invite_channel_id: int,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._platform = platform
        self._repository = repository
        self._invite_channel_id = invite_channel_id
        self._clock = clock

    async def execute(self, request: SendInvitationRequest) -> SentInvitation:
        require_invite_channel(request.channel_id, self._invite_channel_id)
        name = clean_invitee_name(request.invitee_name)
        now = self._clock()
        # Two popups submitted at the same moment could both pass this check, and
        # leave the member one invitation over the limit. That is harmless: the
        # limit only stops one member from using up the server's invite links.
        await require_room_for_invitation(
            self._repository, guild_id=request.guild_id, member_id=request.inviter_id, now=now
        )

        # The link opens the invite channel, where the new member sees who invited them.
        link = await self._platform.create_link(
            channel_id=self._invite_channel_id, lifetime=INVITATION_LIFETIME
        )
        try:
            await self._repository.add(
                Invitation(
                    code=link.code,
                    guild_id=request.guild_id,
                    inviter_id=request.inviter_id,
                    invitee_name=name,
                    created_at=now,
                    expires_at=link.expires_at,
                )
            )
        except Exception:
            # A link the bot does not know about would let people join uncounted.
            await self._platform.delete_link(link.code)
            raise
        return SentInvitation(code=link.code, invitee_name=name, expires_at=link.expires_at)
