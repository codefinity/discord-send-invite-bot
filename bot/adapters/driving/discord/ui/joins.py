"""Discord UI for feature 6: telling the invite channel who joined, and whose invitation they used."""

import discord

from bot.adapters.driving.discord.ui.messages import plural
from bot.core.ports.driving.commands.housekeeping import RecordedJoin


def join_announcement(joined: RecordedJoin, *, community_builder_role_id: int | None) -> str:
    """The announcement of a join: who joined, whose invitation they used, and any role it earned.

    The invitee's name the inviter typed is left out: only the inviter sees it.
    """
    member = f"<@{joined.member_id}>"
    inviter = f"<@{joined.inviter_id}>"
    text = (
        f"\N{PARTY POPPER} {member} just joined, invited by {inviter}! "
        f"That's {plural(joined.inviter_joined, 'member')} who joined with {inviter}'s invitations."
    )
    if joined.became_community_builder and community_builder_role_id is not None:
        text += f"\n\N{SPORTS MEDAL} That makes {inviter} a <@&{community_builder_role_id}>!"
    return text


async def announce_join(
    channel: discord.TextChannel, joined: RecordedJoin, *, community_builder_role_id: int | None
) -> None:
    """Post that a member joined with an invitation, mentioning them and their inviter."""
    await channel.send(
        join_announcement(joined, community_builder_role_id=community_builder_role_id),
        # Both are pinged: the inviter hears their friend arrived, and the
        # new member sees who invited them. The role is not: it would ping
        # everyone who has it.
        allowed_mentions=discord.AllowedMentions(
            users=[discord.Object(id=joined.member_id), discord.Object(id=joined.inviter_id)]
        ),
    )
