"""What the UI shows: the text built from the queries' read models, without connecting to Discord."""

from datetime import timedelta

import pytest

from bot.adapters.driving.discord.ui.joins import join_announcement
from bot.adapters.driving.discord.ui.leaderboard import (
    NOBODY_YET,
    leaderboard_embed,
    leaderboard_line,
    page_count,
    totals_text,
)
from bot.adapters.driving.discord.ui.messages import explain, plural
from bot.adapters.driving.discord.ui.my_invitations import invitation_line, summary_text
from bot.adapters.driving.discord.ui.panel import panel_embeds
from bot.core.domain.errors import InvitationNotWaiting, NotInInviteChannel
from bot.core.domain.invitation import InvitationStatus
from bot.core.ports.driving.commands.housekeeping import RecordedJoin
from bot.core.ports.driving.queries.invitations import InvitationSummary, MyInvitations
from bot.core.ports.driving.queries.leaderboard import Leaderboard, LeaderboardEntry
from tests.fakes import NOW


def entry(rank, member_id=42, sent=3, joined=1):
    return LeaderboardEntry(rank=rank, member_id=member_id, sent=sent, joined=joined)


def board(entries=(), inviters=None, sent=0, joined=0, member=None):
    return Leaderboard(
        entries=tuple(entries),
        inviters=len(entries) if inviters is None else inviters,
        sent=sent,
        joined=joined,
        member=member,
    )


def test_plural():
    assert [plural(n, "invitation") for n in (0, 1, 2)] == ["0 invitations", "1 invitation", "2 invitations"]


@pytest.mark.parametrize(("rank", "place"), [(1, "🥇"), (2, "🥈"), (3, "🥉"), (4, "`#4`")])
def test_leaderboard_line_shows_a_medal_or_the_rank(rank, place):
    assert leaderboard_line(entry(rank)) == f"{place} <@42> · **1** joined · 3 sent"


def test_totals_text():
    assert totals_text(board(sent=1, joined=2)) == "1 invitation sent · 2 members joined"


def test_page_count_is_at_least_one():
    assert [page_count(board(inviters=n)) for n in (0, 20, 21)] == [1, 1, 2]


def test_panel_shows_the_top_inviters_or_invites_the_first():
    empty_intro, empty_top = panel_embeds(board())
    assert empty_top.description == NOBODY_YET
    _, top = panel_embeds(board([entry(1)], sent=3, joined=1))
    assert top.description == "🥇 <@42> · **1** joined · 3 sent"
    assert top.footer.text == "3 invitations sent · 1 member joined"


def test_leaderboard_shows_the_members_own_place():
    embed = leaderboard_embed(board([entry(1)], member=entry(1)), 0)
    assert embed.fields[0].value == "🥇 <@42> · **1** joined · 3 sent"
    embed = leaderboard_embed(board([entry(1)]), 0)
    assert embed.fields[0].value == "You haven't sent any invitations yet."


def summary(status, joined_member_id=None):
    return InvitationSummary(
        code="abc",
        invitee_name="Sam *the* friend",
        status=status,
        sent_at=NOW,
        expires_at=NOW + timedelta(days=7),
        joined_member_id=joined_member_id,
        closed_at=None if status in (InvitationStatus.WAITING, InvitationStatus.EXPIRED) else NOW,
    )


def test_a_waiting_invitation_shows_its_link():
    line = invitation_line(summary(InvitationStatus.WAITING))
    assert line.startswith("⏳ **Sam \\*the\\* friend** · waiting · https://discord.gg/abc · expires <t:")


def test_a_joined_invitation_shows_who_joined_if_known():
    assert "joined as <@7> <t:" in invitation_line(summary(InvitationStatus.JOINED, joined_member_id=7))
    assert "joined <t:" in invitation_line(summary(InvitationStatus.JOINED))


def my(sent=0, joined=0, waiting=0, expired=0, cancelled=0):
    return MyInvitations(sent, joined, waiting, expired, cancelled, recent=(), cancellable=())


def test_summary_text():
    assert summary_text(my()).startswith("You haven't sent any invitations yet.")
    assert summary_text(my(sent=1, waiting=1)) == (
        "You've sent **1 invitation**: **0** joined, **1** waiting and **0** expired."
    )
    assert summary_text(my(sent=2, joined=1, expired=1, cancelled=1)).endswith(
        "1 cancelled invitation doesn't count."
    )


def test_explain_names_the_invite_channel_and_the_reason_an_invitation_cannot_be_cancelled():
    assert "<#10>" in explain(NotInInviteChannel(10))
    assert "already joined" in explain(InvitationNotWaiting(InvitationStatus.JOINED))
    assert "expired" in explain(InvitationNotWaiting(InvitationStatus.EXPIRED))
    assert "already cancelled" in explain(InvitationNotWaiting(InvitationStatus.CANCELLED))


def test_the_panel_mentions_the_community_builder_role_only_when_there_is_one():
    intro, _ = panel_embeds(board())
    assert "role" not in intro.description
    intro, _ = panel_embeds(board(), community_builder_role_id=500)
    assert intro.description.endswith(
        "Once more than 20 people have joined with your invitations, you get the <@&500> role."
    )


def test_the_join_announcement_names_the_inviter_and_any_role_they_earned():
    joined = RecordedJoin(member_id=300, inviter_id=100, inviter_joined=21)
    text = "🎉 <@300> just joined, invited by <@100>! That's 21 members who joined with <@100>'s invitations."
    assert join_announcement(joined, community_builder_role_id=500) == text

    earned = RecordedJoin(member_id=300, inviter_id=100, inviter_joined=21, became_community_builder=True)
    assert join_announcement(earned, community_builder_role_id=500) == text + "\n🏅 That makes <@100> a <@&500>!"
