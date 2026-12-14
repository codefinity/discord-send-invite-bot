"""Discord UI for feature 2: the popup that asks who the member is inviting, and the link they get.

The reply is only for the member: it holds their personal link, which they
pass on to the person they named. The bot also DMs them a copy written for
that person, ready to forward. It cannot DM the person invited: Discord only
lets a bot DM people who share a server with it.
"""

import logging
from datetime import UTC

import discord

from bot.adapters.driving.discord.ui.messages import (
    client_of,
    invite_url,
    plural,
    refuse,
    report_failure,
)
from bot.core.domain.errors import DomainError
from bot.core.domain.invitation import INVITEE_NAME_MAX_LENGTH
from bot.core.ports.driving.commands.invitations import SendInvitationRequest, SentInvitation
from bot.core.ports.driving.queries.invitations import GetInviteAllowanceRequest, InviteAllowance

log = logging.getLogger(__name__)


async def open_invitation_modal(interaction: discord.Interaction) -> None:
    """Open the popup, or refuse first if the member may not send another invitation."""
    request = GetInviteAllowanceRequest(
        guild_id=interaction.guild_id or 0,
        channel_id=interaction.channel_id or 0,
        member_id=interaction.user.id,
    )
    try:
        allowance = await client_of(interaction).use_cases.get_invite_allowance.execute(request)
    except DomainError as error:
        await refuse(interaction, error)
        return
    await interaction.response.send_modal(InvitationModal(allowance))


class InvitationModal(discord.ui.Modal, title="Send an invitation"):
    def __init__(self, allowance: InviteAllowance) -> None:
        super().__init__()
        self._allowance = allowance
        self.invitee_name: discord.ui.TextInput = discord.ui.TextInput(
            placeholder="For example: Sam from work",
            min_length=1,
            max_length=INVITEE_NAME_MAX_LENGTH,
        )
        self.add_item(
            discord.ui.Label(
                text="Who are you inviting?",
                description="Only you will see this name, in My invitations.",
                component=self.invitee_name,
            )
        )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        # Creating the link is a request to Discord, which can take longer than
        # the 3 seconds Discord allows for a reply.
        await interaction.response.defer(ephemeral=True, thinking=True)
        client = client_of(interaction)
        request = SendInvitationRequest(
            guild_id=interaction.guild_id or 0,
            channel_id=interaction.channel_id or 0,
            inviter_id=interaction.user.id,
            invitee_name=self.invitee_name.value,
        )
        try:
            sent = await client.use_cases.send_invitation.execute(request)
        except DomainError as error:
            await refuse(interaction, error)
            return

        shareable = await send_dm_copy(
            interaction.user,
            sent,
            guild_name=interaction.guild.name if interaction.guild is not None else "our server",
            invite_channel_id=client.invite_channel_id,
        )
        left = self._allowance.limit - self._allowance.waiting - 1
        # The link goes in the message itself, so Discord shows it with a
        # preview of the server and it is easy to copy.
        await interaction.followup.send(
            invite_url(sent.code), embed=invitation_card(sent, left, shareable), ephemeral=True
        )
        await client.panel.update()  # The member's count has gone up.

    async def on_error(self, interaction: discord.Interaction, error: Exception, /) -> None:
        await report_failure(interaction, error)


async def send_dm_copy(
    member: discord.abc.User, sent: SentInvitation, *, guild_name: str, invite_channel_id: int
) -> discord.Message | None:
    """DM the member their invitation, ready to pass on, and return the message to pass on.

    Two messages: a note for the member, then the invitation itself, written
    for the person invited. They are kept apart so that forwarding the
    invitation does not forward the note. Discord only lets the bot DM members
    who accept DMs from the server's members; for anyone else this returns None.
    """
    try:
        await member.send(embed=dm_note(sent, invite_channel_id))
        return await member.send(
            shareable_text(sent, guild_name=guild_name, inviter_name=member.display_name)
        )
    except discord.Forbidden:
        log.info("%s doesn't accept DMs, so got their invitation only in the channel", member)
    except discord.HTTPException:
        log.warning("Could not DM %s their invitation", member, exc_info=True)
    return None


def dm_note(sent: SentInvitation, invite_channel_id: int) -> discord.Embed:
    """The DM that tells the member what to do with the next one."""
    name = discord.utils.escape_markdown(sent.invitee_name)
    return discord.Embed(
        title=f"\N{ENVELOPE} Your invitation for {sent.invitee_name}"[:256],
        description=(
            f"The next message is for **{name}**. Forward it to them in Discord (right-click "
            "it, or press and hold it, then choose **Forward**), or copy it into any other app.\n\n"
            "It's for one person: once someone joins with the link, it stops working, "
            f"and it counts for you in <#{invite_channel_id}>."
        ),
        colour=discord.Colour.green(),
    )


def shareable_text(sent: SentInvitation, *, guild_name: str, inviter_name: str) -> str:
    """The invitation, written for the person invited.

    Plain text, with no Discord formatting or timestamps, so it reads the same
    when forwarded in Discord or pasted into any other app. The name the
    inviter typed is left out: it is their own label. The link has a line of
    its own, so it is easy to tap.
    """
    expires = sent.expires_at.astimezone(UTC)
    return (
        f"You're invited to join {guild_name} on Discord! \N{PARTY POPPER}\n"
        f"{inviter_name} sent you this invite:\n"
        f"{invite_url(sent.code)}\n"
        f"It's just for you, and works until {expires.day} {expires:%B %Y, %H:%M} UTC."
    )


def invitation_card(sent: SentInvitation, left: int, shareable: discord.Message | None) -> discord.Embed:
    """Tell the member what to do with their new link, and whether it is in their DMs too."""
    name = discord.utils.escape_markdown(sent.invitee_name)
    description = (
        f"Send **{name}** the link above. It's for one person: once someone joins "
        "with it, it stops working, and it counts for you.\n\n"
        f"It expires {discord.utils.format_dt(sent.expires_at, 'R')}. "
        "You can see it again, or cancel it, in **My invitations**."
    )
    if shareable is not None:
        description += (
            f"\n\n\N{INCOMING ENVELOPE} I've also sent it to [your DMs]({shareable.jump_url}), "
            f"ready to forward to {name}."
        )
    else:
        description += (
            "\n\nI couldn't send you a copy in your DMs: Discord didn't let me message you. "
            "To get one next time, turn on **Direct Messages** in this server's **Privacy Settings**."
        )
    embed = discord.Embed(
        title=f"\N{ENVELOPE} Your invitation for {sent.invitee_name}"[:256],
        description=description,
        colour=discord.Colour.green(),
    )
    if left > 0:
        embed.set_footer(text=f"You can send {plural(left, 'more invitation')} while this one is waiting.")
    else:
        embed.set_footer(text="That's the most you can have waiting at once.")
    return embed
