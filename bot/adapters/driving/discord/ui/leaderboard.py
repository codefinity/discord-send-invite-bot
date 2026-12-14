"""Discord UI for features 5 and 6: how many invitations each member has sent, and how many people joined.

The panel shows the top of the leaderboard; the Leaderboard button shows all
of it, a page at a time, only to the member who clicked.
"""

import math
from collections.abc import Iterable
from typing import Any

import discord

from bot.adapters.driving.discord.ui.messages import client_of, plural, report_failure
from bot.core.ports.driving.queries.leaderboard import (
    GetLeaderboardRequest,
    Leaderboard,
    LeaderboardEntry,
)

# Members on each page. Each line is under 100 characters, so a page fits in
# an embed's 4096.
PAGE_SIZE = 20
MEDALS = {1: "\N{FIRST PLACE MEDAL}", 2: "\N{SECOND PLACE MEDAL}", 3: "\N{THIRD PLACE MEDAL}"}
NOBODY_YET = "No invitations yet. Be the first!"


def leaderboard_line(entry: LeaderboardEntry) -> str:
    """One member's place, such as "🥇 @Sam · 4 joined · 6 sent"."""
    place = MEDALS.get(entry.rank, f"`#{entry.rank}`")
    return (
        f"{place} <@{entry.member_id}> \N{MIDDLE DOT} **{entry.joined}** joined "
        f"\N{MIDDLE DOT} {entry.sent} sent"
    )


def leaderboard_text(entries: Iterable[LeaderboardEntry]) -> str:
    return "\n".join(leaderboard_line(entry) for entry in entries) or NOBODY_YET


def totals_text(board: Leaderboard) -> str:
    """The whole server's numbers, such as "12 invitations sent · 5 members joined"."""
    return f"{plural(board.sent, 'invitation')} sent \N{MIDDLE DOT} {plural(board.joined, 'member')} joined"


def page_count(board: Leaderboard) -> int:
    return max(1, math.ceil(board.inviters / PAGE_SIZE))


async def show_leaderboard(interaction: discord.Interaction) -> None:
    board = await _load_page(interaction, 0)
    if page_count(board) == 1:
        await interaction.response.send_message(embed=leaderboard_embed(board, 0), ephemeral=True)
    else:
        await interaction.response.send_message(
            embed=leaderboard_embed(board, 0), view=LeaderboardPager(0, board), ephemeral=True
        )


async def _load_page(interaction: discord.Interaction, page: int) -> Leaderboard:
    request = GetLeaderboardRequest(
        guild_id=interaction.guild_id or 0,
        offset=page * PAGE_SIZE,
        limit=PAGE_SIZE,
        member_id=interaction.user.id,
    )
    return await client_of(interaction).use_cases.get_leaderboard.execute(request)


def leaderboard_embed(board: Leaderboard, page: int) -> discord.Embed:
    embed = discord.Embed(
        title="\N{TROPHY} Leaderboard",
        description="Members by how many people joined with their invitations, "
        "then by how many invitations they sent.\n\n" + leaderboard_text(board.entries),
        colour=discord.Colour.gold(),
    )
    embed.add_field(
        name="You",
        value=leaderboard_line(board.member)
        if board.member is not None
        else "You haven't sent any invitations yet.",
        inline=False,
    )
    embed.set_footer(text=f"Page {page + 1} of {page_count(board)} \N{MIDDLE DOT} {totals_text(board)}")
    return embed


class LeaderboardPager(discord.ui.View):
    """Previous and Next buttons under the leaderboard."""

    def __init__(self, page: int, board: Leaderboard) -> None:
        super().__init__(timeout=300)
        self._page = page
        self.previous.disabled = page == 0
        self.next.disabled = page + 1 >= page_count(board)

    @discord.ui.button(label="Previous", emoji="\N{BLACK LEFT-POINTING TRIANGLE}️")
    async def previous(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self._show(interaction, self._page - 1)

    @discord.ui.button(label="Next", emoji="\N{BLACK RIGHT-POINTING TRIANGLE}️")
    async def next(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self._show(interaction, self._page + 1)

    async def _show(self, interaction: discord.Interaction, page: int) -> None:
        board = await _load_page(interaction, page)
        if page > 0 and not board.entries:
            # The leaderboard has fewer pages than when it was shown: show its last.
            page = page_count(board) - 1
            board = await _load_page(interaction, page)
        await interaction.response.edit_message(
            embed=leaderboard_embed(board, page), view=LeaderboardPager(page, board)
        )
        self.stop()

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item[Any], /
    ) -> None:
        await report_failure(interaction, error)
