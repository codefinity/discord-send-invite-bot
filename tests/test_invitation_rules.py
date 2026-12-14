"""The domain's rules: invitee names, an invitation's status over time, and the ranking."""

from datetime import timedelta

import pytest

from bot.core.domain.errors import InvalidInviteeName
from bot.core.domain.invitation import (
    INVITEE_NAME_MAX_LENGTH,
    Invitation,
    InvitationStatus,
    clean_invitee_name,
)
from bot.core.domain.leaderboard import InviterCounts, rank_inviters
from tests.fakes import NOW


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Sam", "Sam"),
        ("  Sam  ", "Sam"),
        ("Sam   from\n work", "Sam from work"),
        ("x" * INVITEE_NAME_MAX_LENGTH, "x" * INVITEE_NAME_MAX_LENGTH),
    ],
)
def test_cleans_an_invitee_name(raw, expected):
    assert clean_invitee_name(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "\n", "x" * (INVITEE_NAME_MAX_LENGTH + 1)])
def test_refuses_a_blank_or_long_invitee_name(raw):
    with pytest.raises(InvalidInviteeName):
        clean_invitee_name(raw)


def invitation(status=InvitationStatus.WAITING) -> Invitation:
    return Invitation(
        code="abc",
        guild_id=1,
        inviter_id=2,
        invitee_name="Sam",
        created_at=NOW,
        expires_at=NOW + timedelta(days=7),
        status=status,
        closed_at=None if status is InvitationStatus.WAITING else NOW,
    )


def test_a_waiting_invitation_expires_when_its_link_does():
    waiting = invitation()
    assert waiting.status_at(NOW + timedelta(days=7) - timedelta(seconds=1)) is InvitationStatus.WAITING
    assert waiting.status_at(NOW + timedelta(days=7)) is InvitationStatus.EXPIRED


@pytest.mark.parametrize("status", [InvitationStatus.JOINED, InvitationStatus.CANCELLED])
def test_a_joined_or_cancelled_invitation_never_expires(status):
    assert invitation(status).status_at(NOW + timedelta(days=30)) is status


def test_expired_is_never_stored():
    with pytest.raises(ValueError):
        invitation(InvitationStatus.EXPIRED)


def test_only_cancelled_invitations_do_not_count_as_sent():
    assert [s for s in InvitationStatus if not s.counts_as_sent] == [InvitationStatus.CANCELLED]


def counts(member_id, *, waiting=0, joined=0, cancelled=0):
    return InviterCounts(member_id=member_id, waiting=waiting, joined=joined, cancelled=cancelled)


def test_sent_counts_waiting_and_joined_but_not_cancelled():
    assert counts(1, waiting=2, joined=3, cancelled=4).sent == 5


def test_ranks_by_joins_then_by_invitations_sent():
    ranked = rank_inviters(
        [counts(1, waiting=9), counts(2, joined=1), counts(3, joined=1, waiting=2), counts(4, joined=5)]
    )
    assert [(r.rank, r.counts.member_id) for r in ranked] == [(1, 4), (2, 3), (3, 2), (4, 1)]


def test_members_with_the_same_numbers_share_a_rank():
    ranked = rank_inviters(
        [counts(7, joined=2), counts(5, joined=2), counts(6, joined=1), counts(8, waiting=1)]
    )
    assert [(r.rank, r.counts.member_id) for r in ranked] == [(1, 5), (1, 7), (3, 6), (4, 8)]


def test_members_whose_invitations_were_all_cancelled_are_not_ranked():
    assert rank_inviters([counts(1, cancelled=3)]) == []
