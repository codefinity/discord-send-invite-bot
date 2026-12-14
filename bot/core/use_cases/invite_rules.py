"""Checks shared by SendInvitation and the GetInviteAllowance query, so both refuse alike."""

from datetime import datetime

from bot.core.domain.errors import NotInInviteChannel, TooManyWaitingInvitations
from bot.core.domain.invitation import MAX_WAITING_INVITATIONS
from bot.core.ports.driven.invitation_repository import InvitationRepository


def require_invite_channel(channel_id: int, invite_channel_id: int) -> None:
    """Raise NotInInviteChannel unless the request came from the invite channel."""
    if channel_id != invite_channel_id:
        raise NotInInviteChannel(invite_channel_id)


async def require_room_for_invitation(
    repository: InvitationRepository, *, guild_id: int, member_id: int, now: datetime
) -> int:
    """Return how many invitations the member has waiting, or raise TooManyWaitingInvitations.

    Expired invitations do not count, nor do those someone joined with or that
    were cancelled.
    """
    waiting = await repository.list_waiting(guild_id, expiring_after=now, inviter_id=member_id)
    if len(waiting) >= MAX_WAITING_INVITATIONS:
        raise TooManyWaitingInvitations(MAX_WAITING_INVITATIONS)
    return len(waiting)
