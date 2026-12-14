"""Port for the invite links the bot makes in Discord, and how often they have been used."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class InviteLink:
    code: str  # the link is https://discord.gg/<code>
    expires_at: datetime


class InvitePlatform(ABC):
    @abstractmethod
    async def create_link(self, *, channel_id: int, lifetime: timedelta) -> InviteLink:
        """Create a new invite link to the server that opens the channel and expires after lifetime.

        The link has no limit on its uses: a link that has one disappears once
        it is used up, and the bot could then not tell it was used rather than
        deleted. The bot deletes the link itself as soon as someone joins with
        it. Raises ServerInviteLimitReached when the server already has as many
        invite links as Discord allows.
        """

    @abstractmethod
    async def link_uses(self, channel_id: int) -> dict[str, int]:
        """Return, by code, how many times each invite link to the channel has been used.

        Only links that still exist are included: not those that expired or
        were deleted.
        """

    @abstractmethod
    async def delete_link(self, code: str) -> None:
        """Delete an invite link, so nobody else can join with it. Does nothing if it no longer exists."""
