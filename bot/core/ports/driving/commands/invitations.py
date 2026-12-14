"""Command ports for features 2 and 4: a member sends an invitation, or cancels one."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class SendInvitationRequest:
    guild_id: int
    channel_id: int
    """The channel the member clicked in. Invitations are sent only from the invite channel."""
    inviter_id: int
    invitee_name: str
    """Who the member is inviting, as they typed it."""


@dataclass(frozen=True)
class SentInvitation:
    code: str  # the link is https://discord.gg/<code>
    invitee_name: str  # as saved, without extra spaces
    expires_at: datetime


@dataclass(frozen=True)
class CancelInvitationRequest:
    code: str
    actor_id: int


class SendInvitationUseCase(ABC):
    @abstractmethod
    async def execute(self, request: SendInvitationRequest) -> SentInvitation:
        """Create a personal invite link for the person the member named, record it, and return it.

        Raises NotInInviteChannel, InvalidInviteeName, TooManyWaitingInvitations
        when the member already has MAX_WAITING_INVITATIONS waiting, and
        ServerInviteLimitReached. Whatever goes wrong, no link is left that the
        bot does not know about.
        """


class CancelInvitationUseCase(ABC):
    @abstractmethod
    async def execute(self, request: CancelInvitationRequest) -> None:
        """Delete a waiting invitation's link, so nobody can join with it, and record that it was cancelled.

        Raises InvitationNotFound, NotYourInvitation unless the actor sent it,
        and InvitationNotWaiting if someone has joined with it, or it has
        expired or was cancelled already.
        """
