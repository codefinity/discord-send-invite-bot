"""Makes and reads invite links in Discord (driven adapter for the InvitePlatform port)."""

from datetime import timedelta

import discord

from bot.core.domain.errors import ServerInviteLimitReached
from bot.core.ports.driven.invite_platform import InviteLink, InvitePlatform

AUDIT_LOG_REASON = "Invitation sent with the invite bot"

# Discord's error code when a server already has as many invite links as it allows (1000).
MAXIMUM_INVITES_REACHED = 30016


class DiscordInvitePlatform(InvitePlatform):
    def __init__(self, client: discord.Client) -> None:
        self._client = client

    async def create_link(self, *, channel_id: int, lifetime: timedelta) -> InviteLink:
        channel = self._text_channel(channel_id)
        try:
            # max_uses=0 (no limit): a link with a limit disappears once it is
            # used up, and the bot could not tell that from a deleted link.
            # The bot deletes the link itself after the first join.
            invite = await channel.create_invite(
                max_age=int(lifetime.total_seconds()),
                max_uses=0,
                unique=True,
                reason=AUDIT_LOG_REASON,
            )
        except discord.HTTPException as error:
            if error.code == MAXIMUM_INVITES_REACHED:
                raise ServerInviteLimitReached from error
            raise
        expires_at = invite.expires_at or (discord.utils.utcnow() + lifetime)
        return InviteLink(code=invite.code, expires_at=expires_at)

    async def link_uses(self, channel_id: int) -> dict[str, int]:
        # Needs Manage Channels in the channel. Discord lists only the links that
        # still work, so expired and deleted links are left out.
        invites = await self._text_channel(channel_id).invites()
        return {invite.code: invite.uses or 0 for invite in invites}

    async def delete_link(self, code: str) -> None:
        try:
            await self._client.delete_invite(code, reason=AUDIT_LOG_REASON)
        except discord.NotFound:
            pass  # Already deleted, or expired.

    def _text_channel(self, channel_id: int) -> discord.TextChannel:
        channel = self._client.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            raise LookupError(f"Text channel {channel_id} not found")
        return channel
