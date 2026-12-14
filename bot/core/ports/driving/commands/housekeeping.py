"""Command ports for the work the bot does by itself in response to Discord events.

Feature 6 (recording who joined with an invitation), and keeping Discord and
the database in step.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class RecordJoinRequest:
    guild_id: int
    member_id: int
    """The member who has just joined the server."""


@dataclass(frozen=True)
class RecordedJoin:
    """Whose invitation a new member used, for the announcement."""

    member_id: int
    inviter_id: int
    inviter_joined: int
    """How many people have now joined with the inviter's invitations, this one included."""


class RecordJoinUseCase(ABC):
    @abstractmethod
    async def execute(self, request: RecordJoinRequest) -> RecordedJoin | None:
        """Find the invitation the new member joined with, record the join against its inviter, and delete its link.

        Call it whenever a member joins the server. Returns None if they did not
        join with an invitation's link. If several links were used since the
        last join, the bot cannot tell which one this member used: each counts
        as joined by someone unknown, and None is returned.
        """


class RecordDeletedLinkUseCase(ABC):
    @abstractmethod
    async def execute(self, code: str) -> bool:
        """Record that a waiting invitation was cancelled because its link was deleted in Discord.

        Call it whenever an invite link is deleted, for example by an admin.
        Does nothing for links that are not a waiting invitation's, such as one
        the bot deleted after someone joined with it, or one that expired.
        Returns whether an invitation was cancelled.
        """


class ReconcileInvitationsUseCase(ABC):
    @abstractmethod
    async def execute(self, guild_id: int) -> None:
        """Bring the server's invitations in line with Discord after the bot (re)connects.

        A waiting invitation whose link was used while the bot was offline counts
        as joined by someone unknown, and its link is deleted. One whose link
        was deleted in that time is cancelled.
        """
