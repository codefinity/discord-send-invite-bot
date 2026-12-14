"""Feature 2c: the copy of an invitation the bot DMs to the member who sent it, ready to pass on."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import discord

from bot.adapters.driving.discord.ui.send_invitation import (
    invitation_card,
    send_dm_copy,
    shareable_text,
)
from bot.core.ports.driving.commands.invitations import SentInvitation

SENT = SentInvitation(
    code="abc123",
    invitee_name="Sam from work",
    expires_at=datetime(2026, 12, 21, 14, 30, 59, tzinfo=UTC),
)
JUMP_URL = "https://discord.com/channels/@me/1/2"


class FakeMember:
    """A member the bot can DM, or who doesn't accept DMs (error)."""

    display_name = "Nikhil"

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.dms: list[tuple[str | None, discord.Embed | None]] = []

    async def send(self, content=None, *, embed=None):
        if self.error is not None:
            raise self.error
        self.dms.append((content, embed))
        return SimpleNamespace(jump_url=JUMP_URL, content=content)

    def __str__(self) -> str:
        return self.display_name


def dms_refused() -> discord.Forbidden:
    response = SimpleNamespace(status=403, reason="Forbidden")
    return discord.Forbidden(response, {"code": 50007, "message": "Cannot send messages to this user"})


def send_copy(member):
    return asyncio.run(send_dm_copy(member, SENT, guild_name="Dialectica", invite_channel_id=10))


def test_the_shareable_invitation_is_plain_text_for_the_person_invited():
    text = shareable_text(SENT, guild_name="Dialectica", inviter_name="Nikhil")
    assert text == (
        "You're invited to join Dialectica on Discord! 🎉\n"
        "Nikhil sent you this invite:\n"
        "https://discord.gg/abc123\n"
        "It's just for you, and works until 21 December 2026, 14:30 UTC."
    )
    # Pasted into another app, Discord formatting would show as it is typed.
    assert "**" not in text and "<t:" not in text
    # The name the inviter typed is their own label.
    assert "Sam" not in text


def test_dms_a_note_then_the_invitation_and_returns_the_invitation():
    member = FakeMember()

    shareable = send_copy(member)

    [(note_text, note), (invitation, no_embed)] = member.dms
    assert note_text is None and "The next message is for **Sam from work**" in note.description
    assert "<#10>" in note.description
    # Nothing in the message to forward but the invitation itself.
    assert invitation == shareable_text(SENT, guild_name="Dialectica", inviter_name="Nikhil")
    assert no_embed is None
    assert shareable.content == invitation


def test_a_member_who_does_not_accept_dms_gets_none():
    assert send_copy(FakeMember(error=dms_refused())) is None


def test_the_private_reply_links_to_the_dm_or_says_why_there_is_none():
    sent_card = invitation_card(SENT, left=3, shareable=SimpleNamespace(jump_url=JUMP_URL))
    assert f"[your DMs]({JUMP_URL})" in sent_card.description

    refused_card = invitation_card(SENT, left=3, shareable=None)
    assert "couldn't send you a copy in your DMs" in refused_card.description
    assert "Privacy Settings" in refused_card.description
