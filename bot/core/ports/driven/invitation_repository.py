"""Port for storing the invitations members send, what became of them, and who earned the Community Builder role."""

from abc import ABC, abstractmethod
from datetime import datetime

from bot.core.domain.invitation import Invitation
from bot.core.domain.leaderboard import InviterCounts


class InvitationRepository(ABC):
    @abstractmethod
    async def add(self, invitation: Invitation) -> None:
        """Save a new invitation, which is waiting."""

    @abstractmethod
    async def get(self, code: str) -> Invitation | None:
        """Return the invitation with this link code, or None."""

    @abstractmethod
    async def list_waiting(
        self, guild_id: int, *, expiring_after: datetime, inviter_id: int | None = None
    ) -> list[Invitation]:
        """Return the server's waiting invitations that expire after the given time, newest first.

        Only the invitations of one member, if inviter_id is given.
        """

    @abstractmethod
    async def list_sent_by(self, guild_id: int, inviter_id: int) -> list[Invitation]:
        """Return every invitation the member has made in the server, in any state, newest first."""

    @abstractmethod
    async def count_by_inviter(self, guild_id: int) -> list[InviterCounts]:
        """Return, for each member who has made an invitation in the server, how many are in each stored state."""

    @abstractmethod
    async def mark_joined(self, code: str, *, member_id: int | None, at: datetime) -> bool:
        """Record that someone joined with the invitation, if it is still waiting. Return whether it was.

        member_id is None when someone joined with the link but the bot cannot
        tell who.
        """

    @abstractmethod
    async def mark_cancelled(self, code: str, *, at: datetime) -> bool:
        """Record that the invitation was cancelled, if it is still waiting. Return whether it was."""

    @abstractmethod
    async def list_community_builders(self, guild_id: int) -> set[int]:
        """Return the members the bot has given the Community Builder role in the server."""

    @abstractmethod
    async def add_community_builder(self, guild_id: int, member_id: int, *, at: datetime) -> None:
        """Record that the bot gave the member the Community Builder role. Does nothing if it already had."""
