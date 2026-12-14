"""Features 4 to 6: My invitations and the leaderboard."""

import asyncio
import copy
from datetime import timedelta

import pytest

from bot.core.domain.invitation import InvitationStatus
from bot.core.ports.driving.queries.invitations import (
    InvitationSummary,
    ListMyInvitationsRequest,
)
from bot.core.ports.driving.queries.leaderboard import GetLeaderboardRequest, LeaderboardEntry
from bot.core.use_cases.queries.get_leaderboard import GetLeaderboard
from bot.core.use_cases.queries.list_my_invitations import ListMyInvitations
from tests.fakes import (
    GUILD_ID,
    INVITER_ID,
    NEWCOMER_ID,
    NOW,
    OTHER_GUILD_ID,
    OTHER_INVITER_ID,
    saved_invitation,
)

THIRD_INVITER_ID = 102
HOUR = timedelta(hours=1)


def my_invitations(repository, clock, member_id=INVITER_ID, recent_limit=15):
    use_case = ListMyInvitations(repository=repository, clock=clock)
    request = ListMyInvitationsRequest(guild_id=GUILD_ID, member_id=member_id, recent_limit=recent_limit)
    return asyncio.run(use_case.execute(request))


def leaderboard(repository, **request):
    use_case = GetLeaderboard(repository=repository)
    return asyncio.run(use_case.execute(GetLeaderboardRequest(guild_id=GUILD_ID, **request)))


def one_of_each(repository, inviter_id=INVITER_ID):
    """A waiting, a joined, an expired and a cancelled invitation, oldest to newest."""
    saved_invitation(repository, code=f"expired{inviter_id}", inviter_id=inviter_id, created_at=NOW - timedelta(days=9))
    saved_invitation(
        repository,
        code=f"joined{inviter_id}",
        inviter_id=inviter_id,
        created_at=NOW - 3 * HOUR,
        status=InvitationStatus.JOINED,
        joined_member_id=NEWCOMER_ID,
    )
    saved_invitation(
        repository,
        code=f"cancelled{inviter_id}",
        inviter_id=inviter_id,
        created_at=NOW - 2 * HOUR,
        status=InvitationStatus.CANCELLED,
    )
    saved_invitation(repository, code=f"waiting{inviter_id}", inviter_id=inviter_id, created_at=NOW - HOUR)


# --- ListMyInvitations --------------------------------------------------------


def test_lists_a_members_invitations_newest_first_with_their_status(repository, clock):
    one_of_each(repository)
    one_of_each(repository, inviter_id=OTHER_INVITER_ID)

    mine = my_invitations(repository, clock)

    assert [(s.code, s.status) for s in mine.recent] == [
        (f"waiting{INVITER_ID}", InvitationStatus.WAITING),
        (f"cancelled{INVITER_ID}", InvitationStatus.CANCELLED),
        (f"joined{INVITER_ID}", InvitationStatus.JOINED),
        (f"expired{INVITER_ID}", InvitationStatus.EXPIRED),
    ]
    assert (mine.sent, mine.joined, mine.waiting, mine.expired, mine.cancelled) == (3, 1, 1, 1, 1)
    assert [s.code for s in mine.cancellable] == [f"waiting{INVITER_ID}"]


def test_shows_who_joined_and_when(repository, clock):
    one_of_each(repository)
    joined = next(s for s in my_invitations(repository, clock).recent if s.status is InvitationStatus.JOINED)
    assert joined == InvitationSummary(
        code=f"joined{INVITER_ID}",
        invitee_name="Sam",
        status=InvitationStatus.JOINED,
        sent_at=NOW - 3 * HOUR,
        expires_at=NOW - 3 * HOUR + timedelta(days=7),
        joined_member_id=NEWCOMER_ID,
        closed_at=NOW - 2 * HOUR,
    )


def test_lists_only_the_most_recent_but_counts_them_all(repository, clock):
    for n in range(5):
        saved_invitation(repository, code=f"c{n}", created_at=NOW - n * HOUR)

    mine = my_invitations(repository, clock, recent_limit=2)

    assert [s.code for s in mine.recent] == ["c0", "c1"]
    assert mine.sent == mine.waiting == 5
    assert len(mine.cancellable) == 5  # Every waiting one can be cancelled, listed or not.


def test_a_member_with_no_invitations_gets_an_empty_list(repository, clock):
    mine = my_invitations(repository, clock)
    assert (mine.sent, mine.recent, mine.cancellable) == (0, (), ())


# --- GetLeaderboard -----------------------------------------------------------


def test_ranks_members_by_joins_then_invitations_sent(repository):
    saved_invitation(repository, code="a1", inviter_id=INVITER_ID)
    saved_invitation(repository, code="a2", inviter_id=INVITER_ID)
    saved_invitation(repository, code="b1", inviter_id=OTHER_INVITER_ID, status=InvitationStatus.JOINED)
    saved_invitation(repository, code="c1", inviter_id=THIRD_INVITER_ID, status=InvitationStatus.CANCELLED)

    board = leaderboard(repository)

    assert board.entries == (
        LeaderboardEntry(rank=1, member_id=OTHER_INVITER_ID, sent=1, joined=1),
        LeaderboardEntry(rank=2, member_id=INVITER_ID, sent=2, joined=0),
    )
    assert (board.inviters, board.sent, board.joined) == (2, 3, 1)


def test_returns_one_page_and_the_members_own_place(repository):
    for member_id in range(1, 6):
        for n in range(member_id):
            saved_invitation(repository, code=f"{member_id}-{n}", inviter_id=member_id)

    board = leaderboard(repository, offset=2, limit=2, member_id=5)

    assert [entry.member_id for entry in board.entries] == [3, 2]
    assert [entry.rank for entry in board.entries] == [3, 4]
    assert board.member == LeaderboardEntry(rank=1, member_id=5, sent=5, joined=0)
    assert board.inviters == 5


def test_a_member_who_has_sent_none_has_no_place(repository):
    saved_invitation(repository, code="a", inviter_id=OTHER_INVITER_ID)
    assert leaderboard(repository, member_id=INVITER_ID).member is None


def test_only_counts_the_servers_own_invitations(repository):
    saved_invitation(repository, code="elsewhere", guild_id=OTHER_GUILD_ID)
    board = leaderboard(repository)
    assert (board.entries, board.inviters, board.sent) == ((), 0, 0)


@pytest.mark.parametrize("request_", [{"offset": -1}, {"limit": 0}])
def test_refuses_a_part_that_does_not_exist(repository, request_):
    with pytest.raises(ValueError):
        leaderboard(repository, **request_)


# --- The queries agree, and change nothing ------------------------------------


def test_my_invitations_and_the_leaderboard_count_sent_invitations_alike(repository, clock):
    one_of_each(repository)
    [entry] = leaderboard(repository).entries
    mine = my_invitations(repository, clock)
    assert (entry.sent, entry.joined) == (mine.sent, mine.joined)


def test_queries_change_nothing(repository, clock):
    one_of_each(repository)
    before = copy.deepcopy(repository.__dict__)

    my_invitations(repository, clock)
    leaderboard(repository, member_id=INVITER_ID)

    assert repository.__dict__ == before
