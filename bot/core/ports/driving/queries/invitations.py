"""Query ports for features 2 and 4: whether a member may send an invitation, and the invitations they sent."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from bot.core.domain.invitation import InvitationStatus


@dataclass(frozen=True)
class GetInviteAllowanceRequest:
    guild_id: int
    channel_id: int
    member_id: int


@dataclass(frozen=True)
class InviteAllowance:
    """How many invitations the member has waiting, out of the most they may have at once."""

    waiting: int
    limit: int


@dataclass(frozen=True)
class ListMyInvitationsRequest:
    guild_id: int
    member_id: int
    recent_limit: int = 15
    """How many of the member's most recent invitations to return in full."""


@dataclass(frozen=True)
class InvitationSummary:
    """One invitation, as the member who sent it sees it."""

    code: str
    invitee_name: str
    status: InvitationStatus
    sent_at: datetime
    expires_at: datetime
    joined_member_id: int | None  # None unless someone joined, and the bot could tell who
    closed_at: datetime | None  # when someone joined with it, or it was cancelled


@dataclass(frozen=True)
class MyInvitations:
    """A member's invitations, and how many are in each state."""

    sent: int  # every invitation except cancelled ones: joined + waiting + expired
    joined: int
    waiting: int
    expired: int
    cancelled: int
    recent: tuple[InvitationSummary, ...]  # newest first, at most recent_limit
    cancellable: tuple[InvitationSummary, ...]  # every waiting one, newest first


class GetInviteAllowanceUseCase(ABC):
    @abstractmethod
    async def execute(self, request: GetInviteAllowanceRequest) -> InviteAllowance:
        """Return how many invitations the member has waiting, if they may send another.

        Raises NotInInviteChannel and TooManyWaitingInvitations, as
        SendInvitation does, so the UI can refuse a member before asking them
        who they are inviting. SendInvitation checks again when it runs.
        """


class ListMyInvitationsUseCase(ABC):
    @abstractmethod
    async def execute(self, request: ListMyInvitationsRequest) -> MyInvitations:
        """Return the invitations the member has sent in the server, and what became of them."""
