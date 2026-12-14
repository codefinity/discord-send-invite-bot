"""Gives members roles in Discord (driven adapter for the MemberRoles port)."""

import discord

from bot.core.ports.driven.member_roles import MemberRoles, RoleRefused

AUDIT_LOG_REASON = "Earned with the invite bot"

ROLE_REFUSED = (
    "Discord refused. The bot needs the Manage Roles permission, and its own role"
    " must be above the role it gives in Server Settings > Roles"
)


class DiscordMemberRoles(MemberRoles):
    def __init__(self, client: discord.Client) -> None:
        self._client = client

    async def add_role(self, *, guild_id: int, member_id: int, role_id: int) -> bool:
        guild = self._client.get_guild(guild_id)
        if guild is None:
            raise LookupError(f"Server {guild_id} not found")
        role = guild.get_role(role_id)
        if role is None:
            raise RoleRefused(f"the server has no role with ID {role_id}")

        member = await self._member(guild, member_id)
        if member is None:
            return False
        if member.get_role(role_id) is not None:
            return True
        try:
            await member.add_roles(role, reason=AUDIT_LOG_REASON)
        except discord.Forbidden as error:
            raise RoleRefused(ROLE_REFUSED) from error
        except discord.NotFound:
            return False  # They left in the meantime.
        return True

    @staticmethod
    async def _member(guild: discord.Guild, member_id: int) -> discord.Member | None:
        """The member, or None if they are not in the server."""
        member = guild.get_member(member_id)
        if member is not None:
            return member
        try:
            return await guild.fetch_member(member_id)
        except discord.NotFound:
            return None
