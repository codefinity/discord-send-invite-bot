"""Starts the bot.

This is the composition root: the only place that reads the configuration and
decides which adapters the core uses.
"""

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path

import discord
from dotenv import load_dotenv

from bot.adapters.driven.discord.invite_platform import DiscordInvitePlatform
from bot.adapters.driven.sqlite.invitation_repository import SqliteInvitationRepository
from bot.adapters.driving.discord.client import InviteClient
from bot.adapters.driving.discord.use_cases import UseCases
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.use_cases.commands.cancel_invitation import CancelInvitation
from bot.core.use_cases.commands.reconcile_invitations import ReconcileInvitations
from bot.core.use_cases.commands.record_deleted_link import RecordDeletedLink
from bot.core.use_cases.commands.record_join import RecordJoin
from bot.core.use_cases.commands.send_invitation import SendInvitation
from bot.core.use_cases.queries.get_invite_allowance import GetInviteAllowance
from bot.core.use_cases.queries.get_leaderboard import GetLeaderboard
from bot.core.use_cases.queries.list_my_invitations import ListMyInvitations


@dataclass(frozen=True)
class Settings:
    token: str
    invite_channel_id: int
    database_path: Path


def parse_channel_id(raw: str) -> int:
    """Parse one channel ID, or raise ValueError. Surrounding spaces are ignored."""
    entry = raw.strip()
    if not entry.isdecimal():
        raise ValueError(f"not a channel ID: {raw!r}")
    return int(entry)


def load_settings() -> Settings:
    """Read the settings from the environment, after loading them from .env."""
    load_dotenv()

    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        raise SystemExit("DISCORD_TOKEN is not set. Add the bot's token to the .env file.")

    try:
        invite_channel_id = parse_channel_id(os.getenv("INVITE_CHANNEL_ID", ""))
    except ValueError:
        raise SystemExit(
            "INVITE_CHANNEL_ID must be the numeric ID of the text channel for invitations."
        ) from None

    return Settings(
        token=token,
        invite_channel_id=invite_channel_id,
        database_path=Path(os.getenv("DATABASE_PATH", "bot.db")),
    )


def build_use_cases(
    client: InviteClient, repository: InvitationRepository, invite_channel_id: int
) -> UseCases:
    platform = DiscordInvitePlatform(client)
    # Recording a join and reconciling both decide which links were used, so
    # they take turns.
    link_lock = asyncio.Lock()
    return UseCases(
        send_invitation=SendInvitation(
            platform=platform, repository=repository, invite_channel_id=invite_channel_id
        ),
        cancel_invitation=CancelInvitation(platform=platform, repository=repository),
        record_join=RecordJoin(
            platform=platform,
            repository=repository,
            invite_channel_id=invite_channel_id,
            lock=link_lock,
        ),
        record_deleted_link=RecordDeletedLink(repository=repository),
        reconcile_invitations=ReconcileInvitations(
            platform=platform,
            repository=repository,
            invite_channel_id=invite_channel_id,
            lock=link_lock,
        ),
        get_invite_allowance=GetInviteAllowance(
            repository=repository, invite_channel_id=invite_channel_id
        ),
        list_my_invitations=ListMyInvitations(repository=repository),
        get_leaderboard=GetLeaderboard(repository=repository),
    )


async def run(settings: Settings) -> None:
    repository = await SqliteInvitationRepository.open(settings.database_path)
    try:
        client = InviteClient(invite_channel_id=settings.invite_channel_id)
        client.use_cases = build_use_cases(client, repository, settings.invite_channel_id)
        async with client:
            await client.start(settings.token)
    finally:
        await repository.close()


def main() -> None:
    settings = load_settings()
    discord.utils.setup_logging()
    try:
        asyncio.run(run(settings))
    except KeyboardInterrupt:
        pass
    except discord.PrivilegedIntentsRequired:
        raise SystemExit(
            "Turn on the Server Members Intent in the Discord Developer Portal "
            "(Bot > Privileged Gateway Intents). The bot needs it to see members join."
        ) from None


if __name__ == "__main__":
    main()
