"""Errors for requests the bot refuses because they break a business rule.

The Discord adapter turns each of these into a message for the member.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bot.core.domain.invitation import InvitationStatus


class DomainError(Exception):
    """Base class for requests the bot refuses."""


class NotInInviteChannel(DomainError):
    """Invitations are sent only from the invite channel, and this request came from another."""

    def __init__(self, invite_channel_id: int) -> None:
        super().__init__(invite_channel_id)
        self.invite_channel_id = invite_channel_id


class InvalidInviteeName(DomainError):
    """The name of the person being invited is blank or too long."""


class TooManyWaitingInvitations(DomainError):
    """The member already has as many invitations waiting as a member may have at once."""

    def __init__(self, limit: int) -> None:
        super().__init__(limit)
        self.limit = limit


class InvitationNotFound(DomainError):
    """There is no invitation with this code."""


class NotYourInvitation(DomainError):
    """Only the member who sent an invitation may cancel it."""


class InvitationNotWaiting(DomainError):
    """The invitation can no longer be cancelled: someone joined with it, or it expired or was cancelled."""

    def __init__(self, status: InvitationStatus) -> None:
        super().__init__(status)
        self.status = status


class ServerInviteLimitReached(DomainError):
    """The server has as many invite links as Discord allows. Driven adapters raise it."""
