"""Discord UI for features 1, 3 and 5: the panel in the invite channel.

The panel is one message: how inviting works, the top inviters, and the
buttons that open everything else. Its buttons have fixed custom IDs, so they
keep working after a restart. The bot keeps one panel in the channel: it
redraws it when the numbers change, and moves it to the bottom of the channel
when it announces a join, so the buttons are always close at hand.
"""

import logging
from enum import IntEnum
from typing import TYPE_CHECKING, Any

import discord

from bot.adapters.driving.discord.ui.leaderboard import leaderboard_text, show_leaderboard, totals_text
from bot.adapters.driving.discord.ui.messages import report_failure
from bot.adapters.driving.discord.ui.my_invitations import show_my_invitations
from bot.adapters.driving.discord.ui.send_invitation import open_invitation_modal
from bot.core.domain.community_builder import COMMUNITY_BUILDER_THRESHOLD
from bot.core.domain.invitation import INVITATION_LIFETIME, MAX_WAITING_INVITATIONS
from bot.core.ports.driving.queries.leaderboard import GetLeaderboardRequest, Leaderboard

if TYPE_CHECKING:
    from bot.adapters.driving.discord.client import InviteClient

log = logging.getLogger(__name__)

PANEL_TOP = 10  # members shown on the panel; the Leaderboard button shows them all
# How many of the channel's latest messages the bot looks through for the
# panels it posted before it started.
PANEL_SEARCH_DEPTH = 50
SEND_ID = "invites:send"  # also how the bot recognises its panels


class PanelView(discord.ui.View):
    """The panel's buttons. Registered once in setup_hook, it handles clicks on every panel."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Send an invitation",
        emoji="\N{ENVELOPE}",
        style=discord.ButtonStyle.primary,
        custom_id=SEND_ID,
    )
    async def send(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await open_invitation_modal(interaction)

    @discord.ui.button(label="My invitations", emoji="\N{CLIPBOARD}", custom_id="invites:mine")
    async def mine(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await show_my_invitations(interaction)

    @discord.ui.button(label="Leaderboard", emoji="\N{TROPHY}", custom_id="invites:leaderboard")
    async def leaderboard(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await show_leaderboard(interaction)

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item[Any], /
    ) -> None:
        await report_failure(interaction, error)


def panel_embeds(
    board: Leaderboard, *, community_builder_role_id: int | None = None
) -> list[discord.Embed]:
    """The panel as it looks with these numbers: how it works, then the top inviters."""
    bullet = "\N{BULLET}"
    description = (
        "Click **Send an invitation** to get a personal invite link for someone you'd like "
        "to bring here. I'll also DM you an invitation you can forward to them. "
        "When they join with it, it counts for you.\n\n"
        f"{bullet} Each link is for one person, and works for {INVITATION_LIFETIME.days} days.\n"
        f"{bullet} You can have up to {MAX_WAITING_INVITATIONS} invitations waiting at a time.\n"
        f"{bullet} **My invitations** shows who you've invited and who has joined, "
        "and lets you cancel an invitation.\n"
        f"{bullet} **Leaderboard** shows how many invitations every member has sent."
    )
    if community_builder_role_id is not None:
        # A role mentioned in an embed shows its name, and pings nobody.
        description += (
            f"\n{bullet} Once more than {COMMUNITY_BUILDER_THRESHOLD} people have joined with your "
            f"invitations, you get the <@&{community_builder_role_id}> role."
        )
    intro = discord.Embed(
        title="\N{ENVELOPE} Invite your friends",
        description=description,
        colour=discord.Colour.blurple(),
    )
    top = discord.Embed(
        title="\N{TROPHY} Top inviters",
        description=leaderboard_text(board.entries),
        colour=discord.Colour.gold(),
    )
    top.set_footer(text=totals_text(board))
    return [intro, top]


class _Change(IntEnum):
    NONE = 0
    REDRAW = 1  # edit the panel in place
    REPOST = 2  # post it again at the bottom of the channel, redrawn


class Panel:
    """Keeps one panel in the invite channel, with up-to-date numbers."""

    def __init__(self, client: "InviteClient") -> None:
        self._client = client
        self._message: discord.Message | None = None
        self._looked_for_old_panels = False
        self._wanted = _Change.NONE
        self._busy = False

    async def update(self, *, to_bottom: bool = False) -> None:
        """Redraw the panel, or post it again at the bottom of the channel. Never raises.

        Changes asked for while one is being made are made together once it is
        done, so a burst of invitations does not edit the panel once for each.
        The first update also finds the panel the bot posted before it started.
        """
        self._wanted = max(self._wanted, _Change.REPOST if to_bottom else _Change.REDRAW)
        if self._busy:
            return  # The update in progress makes this change too.
        self._busy = True
        try:
            while self._wanted:
                change, self._wanted = self._wanted, _Change.NONE
                try:
                    await self._make(change)
                except discord.Forbidden:
                    # on_ready has logged which permissions are missing.
                    log.error(
                        "Could not update the panel: the bot is missing a permission in the "
                        "invite channel (Send Messages, Embed Links or Read Message History)"
                    )
                except Exception:
                    log.exception("Could not update the panel")
        finally:
            self._busy = False

    async def _make(self, change: _Change) -> None:
        channel = self._client.invite_channel()
        if channel is None:
            return  # on_ready has logged it.
        if not self._looked_for_old_panels:
            self._message = await self._find_old_panel(channel)
            self._looked_for_old_panels = True

        request = GetLeaderboardRequest(guild_id=channel.guild.id, limit=PANEL_TOP)
        embeds = panel_embeds(
            await self._client.use_cases.get_leaderboard.execute(request),
            community_builder_role_id=self._client.community_builder_role_id,
        )

        if self._message is not None and change is _Change.REDRAW:
            try:
                await self._message.edit(embeds=embeds)
                return
            except discord.NotFound:
                self._message = None  # Someone deleted it: post a new one.

        old, self._message = self._message, await _post(channel, embeds)
        if old is not None:
            await _delete(old)

    async def _find_old_panel(self, channel: discord.TextChannel) -> discord.Message | None:
        """Return the panel posted before the bot started, if it is the channel's last message.

        Any other panels the bot finds are deleted, so the channel has only one.
        """
        me = self._client.user
        kept: discord.Message | None = None
        is_latest = True
        async for message in channel.history(limit=PANEL_SEARCH_DEPTH):
            if me is not None and message.author.id == me.id and _is_panel(message):
                if is_latest:
                    kept = message
                else:
                    await _delete(message)
            is_latest = False
        return kept


def _is_panel(message: discord.Message) -> bool:
    return any(
        getattr(child, "custom_id", None) == SEND_ID
        for row in message.components
        for child in getattr(row, "children", ())
    )


async def _post(channel: discord.TextChannel, embeds: list[discord.Embed]) -> discord.Message:
    view = PanelView()
    message = await channel.send(embeds=embeds, view=view)
    # The PanelView registered in setup_hook handles clicks on every panel,
    # including panels posted before a restart. Stop this copy so discord.py
    # does not keep a view in memory for every panel ever posted.
    view.stop()
    return message


async def _delete(message: discord.Message) -> None:
    try:
        await message.delete()
    except discord.NotFound:
        pass  # Already deleted.
    except discord.HTTPException:
        log.warning("Could not delete the old panel %s", message.id, exc_info=True)
