"""Discord UI for feature 6: telling the invite channel who joined, and whose invitation they used."""

import discord

from bot.adapters.driving.discord.ui.messages import plural
from bot.core.ports.driving.commands.housekeeping import RecordedJoin


async def announce_join(channel: discord.TextChannel, joined: RecordedJoin) -> None:
    """Post that a member joined with an invitation, mentioning them and their inviter.

    The invitee's name the inviter typed is left out: only the inviter sees it.
    """
    member = f"<@{joined.member_id}>"
    inviter = f"<@{joined.inviter_id}>"
    await channel.send(
        f"\N{PARTY POPPER} {member} just joined, invited by {inviter}! "
        f"That's {plural(joined.inviter_joined, 'member')} who joined with {inviter}'s invitations.",
        # Both are pinged: the inviter hears their friend arrived, and the
        # new member sees who invited them.
        allowed_mentions=discord.AllowedMentions(
            users=[discord.Object(id=joined.member_id), discord.Object(id=joined.inviter_id)]
        ),
    )
