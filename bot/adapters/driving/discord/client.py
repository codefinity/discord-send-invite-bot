"""The Discord client: receives events from Discord and hands them to the core (driving adapter).

Clicks on the panel's buttons are handled by the views in ui/; this module
handles the events that are not clicks: the bot connecting, members joining,
and invite links being deleted.
"""

import logging
from collections.abc import Awaitable

import discord

from bot.adapters.driving.discord.permissions import (
    bot_role_name,
    permission_problems,
    role_problems,
)
from bot.adapters.driving.discord.ui.joins import announce_join
from bot.adapters.driving.discord.ui.panel import Panel, PanelView
from bot.adapters.driving.discord.use_cases import UseCases
from bot.core.domain.community_builder import COMMUNITY_BUILDER_THRESHOLD
from bot.core.ports.driving.commands.housekeeping import RecordJoinRequest

log = logging.getLogger(__name__)

MISSING_PERMISSION = "the bot is missing a permission in the invite channel (see the error when it connected)"


class InviteClient(discord.Client):
    def __init__(self, *, invite_channel_id: int, community_builder_role_id: int | None) -> None:
        intents = discord.Intents.none()
        intents.guilds = True  # channels, and the bot's own permissions in them
        intents.members = True  # members joining (privileged: turn it on in the Developer Portal)
        intents.invites = True  # invite links being deleted
        # No message pings anyone unless it says so (see ui/joins.py).
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        self.invite_channel_id = invite_channel_id
        self.community_builder_role_id = community_builder_role_id  # None: nobody is given it
        self.panel = Panel(self)
        self._use_cases: UseCases | None = None

    # The use cases need an InvitePlatform, which needs this client, so main.py
    # sets them after creating the client instead of passing them in.
    @property
    def use_cases(self) -> UseCases:
        if self._use_cases is None:
            raise RuntimeError("main.py must set use_cases before the bot starts")
        return self._use_cases

    @use_cases.setter
    def use_cases(self, use_cases: UseCases) -> None:
        self._use_cases = use_cases

    def invite_channel(self) -> discord.TextChannel | None:
        channel = self.get_channel(self.invite_channel_id)
        return channel if isinstance(channel, discord.TextChannel) else None

    async def setup_hook(self) -> None:
        # Handle clicks on every panel, including those posted before a restart.
        self.add_view(PanelView())

    async def on_ready(self) -> None:
        channel = self.invite_channel()
        if channel is None:
            log.error(
                "Channel %s in INVITE_CHANNEL_ID is not a text channel the bot can see",
                self.invite_channel_id,
            )
            return
        log.info("Sending invitations from %r in %r", channel.name, channel.guild.name)
        problems = permission_problems(channel, channel.guild.me)
        if problems:
            log.error(
                "The bot is missing these permissions in %r:\n%s\n"
                "To fix it: in Discord, open the channel's settings > Permissions, add the role %r, "
                "set each of these to allow (green tick), save, and restart the bot "
                "(docs/Configure.md, step 3).",
                channel.name,
                "\n".join(f"  - {problem}" for problem in problems),
                bot_role_name(channel.guild, channel.guild.me),
            )
        self._check_community_builder_role(channel.guild)

        # Links may have been used or deleted while the bot was offline. This
        # also gives the Community Builder role to anyone who earned it then.
        await _log_failure(
            "reconcile invitations", self.use_cases.reconcile_invitations.execute(channel.guild.id)
        )
        await self.panel.update()

    def _check_community_builder_role(self, guild: discord.Guild) -> None:
        """Log whether the bot can give the Community Builder role, and what to change if not."""
        if self.community_builder_role_id is None:
            log.warning(
                "COMMUNITY_BUILDER_ROLE_ID is not set, so nobody is given the Community Builder "
                "role (docs/Configure.md, step 4)"
            )
            return
        problems = role_problems(guild, guild.me, self.community_builder_role_id)
        if problems:
            log.error(
                "The bot can't give the Community Builder role:\n%s\n"
                "Fix it and restart the bot: it then gives the role to everyone who has earned it "
                "(docs/Configure.md, step 4).",
                "\n".join(f"  - {problem}" for problem in problems),
            )
            return
        role = guild.get_role(self.community_builder_role_id)
        log.info(
            "Giving %r to members once more than %d people joined with their invitations",
            role.name if role else self.community_builder_role_id,
            COMMUNITY_BUILDER_THRESHOLD,
        )

    async def on_member_join(self, member: discord.Member) -> None:
        channel = self.invite_channel()
        if channel is None or member.guild.id != channel.guild.id or member.bot:
            return  # Bots are added by an admin, not with invite links.
        try:
            joined = await self.use_cases.record_join.execute(
                RecordJoinRequest(guild_id=member.guild.id, member_id=member.id)
            )
        except discord.Forbidden:
            log.error("Could not record how %s joined: %s", member, MISSING_PERMISSION)
            return
        except Exception:
            log.exception("Could not record how %s joined", member)
            return
        if joined is not None:
            await _log_failure(
                "announce a join",
                announce_join(channel, joined, community_builder_role_id=self.community_builder_role_id),
            )
        # The announcement goes below the panel, so the panel moves under it.
        # Even without one, several invitations may have been joined at once.
        await self.panel.update(to_bottom=joined is not None)

    async def on_invite_delete(self, invite: discord.Invite) -> None:
        try:
            cancelled = await self.use_cases.record_deleted_link.execute(invite.code)
        except Exception:
            log.exception("Could not record that invite link %s was deleted", invite.code)
            return
        if cancelled:
            await self.panel.update()


async def _log_failure(what: str, work: Awaitable[None]) -> None:
    """Run one piece of work, logging a failure so the next piece still runs."""
    try:
        await work
    except discord.Forbidden:
        log.error("Could not %s: %s", what, MISSING_PERMISSION)
    except Exception:
        log.exception("Could not %s", what)
