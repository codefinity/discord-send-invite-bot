"""Discord UI for features 4 and 6: a member's own invitations, who joined with them, and cancelling one.

Shown only to the member who clicked My invitations.
"""

from typing import Any

import discord

from bot.adapters.driving.discord.ui.messages import (
    client_of,
    explain,
    invite_url,
    plural,
    report_failure,
)
from bot.core.domain.errors import DomainError
from bot.core.domain.invitation import InvitationStatus
from bot.core.ports.driving.commands.invitations import CancelInvitationRequest
from bot.core.ports.driving.queries.invitations import (
    InvitationSummary,
    ListMyInvitationsRequest,
    MyInvitations,
)

# How many of the member's most recent invitations are listed. Each line is at
# most about 250 characters, so they fit in an embed's 4096.
SHOWN = 15
NAME_SHOWN = 50  # characters of each invitee's name, to keep the lines short
# A Discord select menu can list at most 25 options.
MAX_CANCELLABLE_LISTED = 25

STATUS_ICONS = {
    InvitationStatus.WAITING: "\N{HOURGLASS WITH FLOWING SAND}",
    InvitationStatus.JOINED: "\N{WHITE HEAVY CHECK MARK}",
    InvitationStatus.EXPIRED: "\N{HOURGLASS}",
    InvitationStatus.CANCELLED: "\N{HEAVY MULTIPLICATION X}️",
}


async def show_my_invitations(interaction: discord.Interaction) -> None:
    mine = await _load(interaction)
    picker = _picker_for(mine)
    if picker is None:
        await interaction.response.send_message(embed=my_invitations_embed(mine), ephemeral=True)
    else:
        await interaction.response.send_message(
            embed=my_invitations_embed(mine), view=picker, ephemeral=True
        )


async def _load(interaction: discord.Interaction) -> MyInvitations:
    request = ListMyInvitationsRequest(
        guild_id=interaction.guild_id or 0, member_id=interaction.user.id, recent_limit=SHOWN
    )
    return await client_of(interaction).use_cases.list_my_invitations.execute(request)


def _picker_for(mine: MyInvitations) -> "CancelPicker | None":
    # Without a waiting invitation there is nothing to cancel, so no menu.
    return CancelPicker(mine.cancellable) if mine.cancellable else None


def my_invitations_embed(mine: MyInvitations) -> discord.Embed:
    embed = discord.Embed(
        title="\N{CLIPBOARD} Your invitations",
        description=summary_text(mine),
        colour=discord.Colour.blurple(),
    )
    if mine.recent:
        embed.description += "\n\n" + "\n".join(invitation_line(summary) for summary in mine.recent)
    total = mine.sent + mine.cancelled
    if total > len(mine.recent):
        embed.set_footer(text=f"Showing your {len(mine.recent)} most recent of {total} invitations.")
    return embed


def summary_text(mine: MyInvitations) -> str:
    if mine.sent == 0 and mine.cancelled == 0:
        return "You haven't sent any invitations yet. Click **Send an invitation** to send one."
    text = (
        f"You've sent **{plural(mine.sent, 'invitation')}**: **{mine.joined}** joined, "
        f"**{mine.waiting}** waiting and **{mine.expired}** expired."
    )
    if mine.cancelled:
        text += f" {plural(mine.cancelled, 'cancelled invitation')} {'doesn' if mine.cancelled == 1 else 'don'}'t count."
    return text


def invitation_line(summary: InvitationSummary) -> str:
    """One invitation, such as "✅ **Sam** · joined as @Sam 2 days ago"."""
    name = summary.invitee_name
    if len(name) > NAME_SHOWN:
        name = name[: NAME_SHOWN - 1] + "\N{HORIZONTAL ELLIPSIS}"
    start = f"{STATUS_ICONS[summary.status]} **{discord.utils.escape_markdown(name)}** \N{MIDDLE DOT}"
    closed = summary.closed_at or summary.sent_at
    match summary.status:
        case InvitationStatus.WAITING:
            return (
                f"{start} waiting \N{MIDDLE DOT} {invite_url(summary.code)} \N{MIDDLE DOT} "
                f"expires {discord.utils.format_dt(summary.expires_at, 'R')}"
            )
        case InvitationStatus.JOINED:
            who = f" as <@{summary.joined_member_id}>" if summary.joined_member_id is not None else ""
            return f"{start} joined{who} {discord.utils.format_dt(closed, 'R')}"
        case InvitationStatus.EXPIRED:
            return f"{start} expired {discord.utils.format_dt(summary.expires_at, 'R')}"
        case InvitationStatus.CANCELLED:
            return f"{start} cancelled {discord.utils.format_dt(closed, 'R')}"


class CancelPicker(discord.ui.View):
    """A menu of the member's waiting invitations, to cancel one."""

    def __init__(self, cancellable: tuple[InvitationSummary, ...]) -> None:
        super().__init__(timeout=300)
        self._names = {summary.code: summary.invitee_name for summary in cancellable}
        self._select: discord.ui.Select = discord.ui.Select(
            placeholder="Cancel an invitation\N{HORIZONTAL ELLIPSIS}",
            options=[
                discord.SelectOption(
                    label=summary.invitee_name[:100],
                    value=summary.code,
                    description=f"Link: discord.gg/{summary.code}"[:100],
                )
                for summary in cancellable[:MAX_CANCELLABLE_LISTED]
            ],
        )
        self._select.callback = self._chosen
        self.add_item(self._select)

    async def _chosen(self, interaction: discord.Interaction) -> None:
        [code] = self._select.values
        await interaction.response.defer()
        client = client_of(interaction)
        try:
            await client.use_cases.cancel_invitation.execute(
                CancelInvitationRequest(code=code, actor_id=interaction.user.id)
            )
        except DomainError as error:
            note = explain(error)
        else:
            name = discord.utils.escape_markdown(self._names.get(code, code))
            note = f"Cancelled your invitation for **{name}**. Its link no longer works."

        # Show the list again, as it is now.
        mine = await _load(interaction)
        await interaction.edit_original_response(
            content=note, embed=my_invitations_embed(mine), view=_picker_for(mine)
        )
        self.stop()
        await client.panel.update()  # The member's count may have gone down.

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item[Any], /
    ) -> None:
        await report_failure(interaction, error)
