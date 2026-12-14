"""Finding the invitations whose link was used, shared by RecordJoin and ReconcileInvitations.

Discord does not say which invite link a new member used. It does count how
many times each link has been used, and the bot deletes an invitation's link as
soon as someone joins with it. So a waiting invitation whose link has been used
at all is one somebody has just joined with.
"""

import logging
from dataclasses import dataclass
from datetime import datetime

from bot.core.domain.invitation import Invitation
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.ports.driven.invite_platform import InvitePlatform

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LinkCheck:
    used: list[Invitation]  # waiting invitations whose link has been used
    gone: list[Invitation]  # waiting invitations whose link no longer exists in Discord


async def check_links(
    platform: InvitePlatform,
    repository: InvitationRepository,
    *,
    guild_id: int,
    channel_id: int,
    expiring_after: datetime,
) -> LinkCheck:
    """Compare the server's waiting invitations that expire after the given time with their links in Discord."""
    waiting = await repository.list_waiting(guild_id, expiring_after=expiring_after)
    if not waiting:
        return LinkCheck(used=[], gone=[])  # Nothing to ask Discord about.
    uses = await platform.link_uses(channel_id)
    return LinkCheck(
        used=[invitation for invitation in waiting if uses.get(invitation.code, 0) > 0],
        gone=[invitation for invitation in waiting if invitation.code not in uses],
    )


async def close_used_invitation(
    platform: InvitePlatform,
    repository: InvitationRepository,
    invitation: Invitation,
    *,
    member_id: int | None,
    at: datetime,
) -> bool:
    """Record that someone joined with the invitation, then delete its link. Return whether it was still waiting.

    The join is recorded first: once the link is gone, the bot could no longer
    tell that it was used. A link that cannot be deleted is only logged; the
    invitation stays joined, and anyone else who joins with the link is not
    counted.
    """
    joined = await repository.mark_joined(invitation.code, member_id=member_id, at=at)
    try:
        await platform.delete_link(invitation.code)
    except Exception:
        log.exception("Could not delete the link of invitation %s after someone joined with it", invitation.code)
    return joined
