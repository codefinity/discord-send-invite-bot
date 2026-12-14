"""The invitation: a personal invite link that one member sends to one person, and its rules."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum

from bot.core.domain.errors import InvalidInviteeName

# How long an invitation's link works. Discord lets an invite link last at most
# 7 days, unless it never expires.
INVITATION_LIFETIME = timedelta(days=7)

# How many invitations a member may have waiting at once (sent, not used yet,
# not expired). Discord allows a server only about 1000 invite links in all, so
# this stops one member from using them up. A member who reaches it can cancel
# one with My invitations.
MAX_WAITING_INVITATIONS = 10

# The name of the person being invited, as the inviter types it. Only the
# inviter sees it, so they can tell their invitations apart.
INVITEE_NAME_MAX_LENGTH = 100


class InvitationStatus(Enum):
    WAITING = "waiting"  # the link works, and nobody has joined with it yet
    JOINED = "joined"  # someone joined the server with the link
    EXPIRED = "expired"  # the link expired before anyone joined with it
    CANCELLED = "cancelled"  # the inviter cancelled it, or someone deleted its link

    @property
    def counts_as_sent(self) -> bool:
        """Whether an invitation in this state counts towards the invitations its member has sent.

        A cancelled invitation does not: its link was withdrawn, and counting it
        would let members raise their count by sending and cancelling.
        """
        return self is not InvitationStatus.CANCELLED


@dataclass(frozen=True)
class Invitation:
    """An invitation one member sent, and what became of it."""

    code: str  # the invite link's code: the link is https://discord.gg/<code>
    guild_id: int
    inviter_id: int
    invitee_name: str
    created_at: datetime
    expires_at: datetime
    # The status as stored. Never EXPIRED: whether a waiting invitation has
    # expired depends on the time, so it is worked out by status_at.
    status: InvitationStatus = InvitationStatus.WAITING
    # Who joined with the link. None while waiting, and also when someone joined
    # but the bot could not tell who (see docs/Architecture.md).
    joined_member_id: int | None = None
    closed_at: datetime | None = None  # when someone joined with it, or it was cancelled

    def __post_init__(self) -> None:
        if self.status is InvitationStatus.EXPIRED:
            raise ValueError("EXPIRED is worked out from expires_at, never stored")

    def status_at(self, now: datetime) -> InvitationStatus:
        """The invitation's status at the given time."""
        if self.status is InvitationStatus.WAITING and self.expires_at <= now:
            return InvitationStatus.EXPIRED
        return self.status


def clean_invitee_name(raw: str) -> str:
    """Return the invitee's name on one line, without extra spaces, or raise InvalidInviteeName."""
    name = " ".join(raw.split())
    if not 1 <= len(name) <= INVITEE_NAME_MAX_LENGTH:
        raise InvalidInviteeName
    return name


def utc_now() -> datetime:
    """The current time, in UTC. Use cases take it as their clock, so tests can replace it."""
    return datetime.now(UTC)
