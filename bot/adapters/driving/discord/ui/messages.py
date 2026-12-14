"""Replies and error handling shared by the Discord UI."""

import logging
from typing import TYPE_CHECKING, cast

import discord

from bot.core.domain.errors import (
    DomainError,
    InvalidInviteeName,
    InvitationNotFound,
    InvitationNotWaiting,
    NotInInviteChannel,
    NotYourInvitation,
    ServerInviteLimitReached,
    TooManyWaitingInvitations,
)
from bot.core.domain.invitation import INVITEE_NAME_MAX_LENGTH, InvitationStatus

if TYPE_CHECKING:
    from bot.adapters.driving.discord.client import InviteClient

log = logging.getLogger(__name__)


def client_of(interaction: discord.Interaction) -> "InviteClient":
    return cast("InviteClient", interaction.client)


def invite_url(code: str) -> str:
    return f"https://discord.gg/{code}"


def plural(count: int, word: str) -> str:
    """Such as "1 invitation" or "3 invitations"."""
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def explain(error: DomainError) -> str:
    """Tell the member, in plain words, why the bot refused."""
    match error:
        case NotInInviteChannel(invite_channel_id=channel_id):
            return f"Invitations are sent from <#{channel_id}>. Use the buttons there."
        case InvalidInviteeName():
            return f"Enter the name of the person you're inviting, up to {INVITEE_NAME_MAX_LENGTH} characters."
        case TooManyWaitingInvitations(limit=limit):
            return (
                f"You already have {limit} invitations waiting, the most you can have at a time. "
                "Cancel one in **My invitations**, or wait until one is used or expires."
            )
        case InvitationNotFound():
            return "I can't find that invitation."
        case NotYourInvitation():
            return "You can only cancel invitations you sent."
        case InvitationNotWaiting(status=InvitationStatus.JOINED):
            return "Someone has already joined with that invitation, so it can't be cancelled."
        case InvitationNotWaiting(status=InvitationStatus.EXPIRED):
            return "That invitation has already expired."
        case InvitationNotWaiting():
            return "That invitation is already cancelled."
        case ServerInviteLimitReached():
            return (
                "This server has as many invite links as Discord allows. Ask a server admin to "
                "delete some old ones (Server Settings > Invites), then try again."
            )
        case _:
            return "I couldn't do that."


async def reply(interaction: discord.Interaction, message: str) -> None:
    """Send a reply only the member can see, whether or not the interaction was answered yet."""
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


async def refuse(interaction: discord.Interaction, error: DomainError) -> None:
    await reply(interaction, explain(error))


async def report_failure(interaction: discord.Interaction, error: Exception) -> None:
    """Log an unexpected error and tell the member something went wrong."""
    log.error("Handling an interaction failed", exc_info=error)
    if isinstance(error, discord.Forbidden):
        message = (
            "I'm missing a permission I need for that. "
            "Ask a server admin to check my permissions in this channel."
        )
    else:
        message = "Something went wrong. Please try again."
    await reply(interaction, message)
