"""Working out why the bot lacks a permission in the invite channel, so the log can say what to change.

Discord works out a member's permissions in a channel in this order: what
their roles have server-wide; then the channel's overrides for @everyone;
then its overrides for the member's roles, where an allow on any role beats a
deny on another; then the channel's override for the member alone. A channel
synced with its category has the category's overrides. On top of that, a
member who can't send messages loses Embed Links, and one who can't view the
channel loses everything.
"""

import discord

# What the bot needs in the invite channel: discord.py's name, and the name
# Discord shows in the channel's Permissions settings.
REQUIRED_PERMISSIONS = {
    "view_channel": "View Channel",
    "send_messages": "Send Messages",
    "embed_links": "Embed Links",
    "read_message_history": "Read Message History",
    "create_instant_invite": "Create Invite",
    "manage_channels": "Manage Channel",
}


def permission_problems(channel: discord.abc.GuildChannel, me: discord.Member) -> list[str]:
    """Return a line for each permission the bot lacks in the channel, saying what takes it away."""
    have = channel.permissions_for(me)
    return [
        f"{name}: {_why_missing(channel, me, have, flag)}"
        for flag, name in REQUIRED_PERMISSIONS.items()
        if not getattr(have, flag)
    ]


def bot_role_name(guild: discord.Guild, me: discord.Member) -> str:
    """The role to allow the permissions to: the one Discord made for the bot, if it still exists."""
    role = guild.self_role or me.top_role
    return role.name


def _why_missing(
    channel: discord.abc.GuildChannel, me: discord.Member, have: discord.Permissions, flag: str
) -> str:
    if flag != "view_channel" and not have.view_channel:
        return "the bot can't view the channel, and Discord takes every permission away then"
    if flag == "embed_links" and not have.send_messages:
        return "Discord takes it away while the bot can't send messages; allow it along with Send Messages"

    if getattr(channel.overwrites_for(me), flag) is False:
        return "the channel has an override for the bot itself that denies it"

    role_overrides = [(role, channel.overwrites_for(role)) for role in me.roles if not role.is_default()]
    denying = [role.name for role, override in role_overrides if getattr(override, flag) is False]
    if denying:  # No role allows it, or the bot would have it.
        return f"the channel's overrides deny it to the bot's role {', '.join(map(repr, denying))}"

    if getattr(channel.overwrites_for(channel.guild.default_role), flag) is False:
        return (
            "the channel (or its category) denies it to @everyone, which includes the bot, "
            "and doesn't allow it to the bot's role"
        )
    if not getattr(me.guild_permissions, flag):
        return "the bot's roles don't have it, and the channel doesn't allow it to the bot's role"
    return "Discord doesn't say why"
