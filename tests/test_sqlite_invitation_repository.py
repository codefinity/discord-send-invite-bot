import asyncio
import sqlite3
from datetime import timedelta

import pytest

from bot.adapters.driven.sqlite.invitation_repository import SqliteInvitationRepository
from bot.core.domain.invitation import Invitation, InvitationStatus
from bot.core.domain.leaderboard import InviterCounts
from tests.fakes import NOW

GUILD_ID = 1234567890123456789  # realistic 18- and 19-digit Discord IDs
INVITER_ID = 234567890123456789
OTHER_INVITER_ID = 3
NEWCOMER_ID = 4


def invitation(code="abc", *, inviter_id=INVITER_ID, guild_id=GUILD_ID, created_at=NOW, name="Sam"):
    return Invitation(
        code=code,
        guild_id=guild_id,
        inviter_id=inviter_id,
        invitee_name=name,
        created_at=created_at,
        expires_at=created_at + timedelta(days=7),
    )


def run(path, scenario):
    """Open the database, run the scenario with it, and close it."""

    async def wrapper():
        repository = await SqliteInvitationRepository.open(path)
        try:
            return await scenario(repository)
        finally:
            await repository.close()

    return asyncio.run(wrapper())


def rows(path):
    with sqlite3.connect(path) as db:
        return db.execute(
            "SELECT code, status, created_at, expires_at, closed_at FROM invitations ORDER BY code"
        ).fetchall()


def test_add_and_get_return_the_same_invitation(tmp_path):
    path = tmp_path / "bot.db"

    async def scenario(repository):
        await repository.add(invitation(name="Sam from work"))
        return await repository.get("abc"), await repository.get("unknown")

    saved, unknown = run(path, scenario)

    assert saved == invitation(name="Sam from work")
    assert unknown is None
    # Stored in the format of CURRENT_TIMESTAMP, in UTC.
    assert rows(path) == [("abc", "waiting", "2026-12-14 12:00:00", "2026-12-21 12:00:00", None)]


def test_opening_an_existing_database_keeps_its_rows(tmp_path):
    path = tmp_path / "bot.db"

    async def add(repository):
        await repository.add(invitation())

    async def just_open(repository):
        pass

    run(path, add)
    run(path, just_open)
    assert len(rows(path)) == 1


def test_list_waiting_filters_by_server_expiry_and_inviter_newest_first(tmp_path):
    async def scenario(repository):
        await repository.add(invitation("old", created_at=NOW - timedelta(hours=2)))
        await repository.add(invitation("new", created_at=NOW - timedelta(hours=1)))
        await repository.add(invitation("expired", created_at=NOW - timedelta(days=8)))
        await repository.add(invitation("elsewhere", guild_id=99))
        await repository.add(invitation("theirs", inviter_id=OTHER_INVITER_ID))
        await repository.add(invitation("joined"))
        await repository.mark_joined("joined", member_id=NEWCOMER_ID, at=NOW)
        everyone = await repository.list_waiting(GUILD_ID, expiring_after=NOW)
        mine = await repository.list_waiting(GUILD_ID, expiring_after=NOW, inviter_id=INVITER_ID)
        return [i.code for i in everyone], [i.code for i in mine]

    everyone, mine = run(tmp_path / "bot.db", scenario)

    assert everyone == ["theirs", "new", "old"]
    assert mine == ["new", "old"]


def test_list_sent_by_returns_every_state_newest_first(tmp_path):
    async def scenario(repository):
        await repository.add(invitation("a", created_at=NOW - timedelta(days=9)))
        await repository.add(invitation("b", created_at=NOW - timedelta(hours=2)))
        await repository.add(invitation("c", created_at=NOW - timedelta(hours=1)))
        await repository.add(invitation("theirs", inviter_id=OTHER_INVITER_ID))
        await repository.mark_cancelled("b", at=NOW)
        return await repository.list_sent_by(GUILD_ID, INVITER_ID)

    sent = run(tmp_path / "bot.db", scenario)

    assert [(i.code, i.status) for i in sent] == [
        ("c", InvitationStatus.WAITING),
        ("b", InvitationStatus.CANCELLED),
        ("a", InvitationStatus.WAITING),  # expired, which status_at works out
    ]


def test_mark_joined_records_the_member_once(tmp_path):
    async def scenario(repository):
        await repository.add(invitation())
        first = await repository.mark_joined("abc", member_id=NEWCOMER_ID, at=NOW + timedelta(hours=1))
        again = await repository.mark_joined("abc", member_id=99, at=NOW + timedelta(hours=2))
        cancel = await repository.mark_cancelled("abc", at=NOW + timedelta(hours=3))
        return first, again, cancel, await repository.get("abc")

    first, again, cancel, saved = run(tmp_path / "bot.db", scenario)

    assert (first, again, cancel) == (True, False, False)
    assert saved.status is InvitationStatus.JOINED
    assert saved.joined_member_id == NEWCOMER_ID
    assert saved.closed_at == NOW + timedelta(hours=1)


def test_a_join_by_someone_unknown_has_no_member(tmp_path):
    async def scenario(repository):
        await repository.add(invitation())
        await repository.mark_joined("abc", member_id=None, at=NOW)
        return await repository.get("abc")

    saved = run(tmp_path / "bot.db", scenario)
    assert (saved.status, saved.joined_member_id) == (InvitationStatus.JOINED, None)


def test_mark_cancelled_only_cancels_a_waiting_invitation(tmp_path):
    async def scenario(repository):
        await repository.add(invitation())
        return (
            await repository.mark_cancelled("abc", at=NOW),
            await repository.mark_cancelled("abc", at=NOW),
            await repository.mark_cancelled("unknown", at=NOW),
            await repository.get("abc"),
        )

    first, again, unknown, saved = run(tmp_path / "bot.db", scenario)
    assert (first, again, unknown) == (True, False, False)
    assert (saved.status, saved.closed_at) == (InvitationStatus.CANCELLED, NOW)


def test_count_by_inviter_counts_each_stored_state(tmp_path):
    async def scenario(repository):
        for code in ("w1", "w2", "j1", "c1"):
            await repository.add(invitation(code))
        await repository.add(invitation("theirs", inviter_id=OTHER_INVITER_ID))
        await repository.add(invitation("elsewhere", guild_id=99))
        await repository.mark_joined("j1", member_id=NEWCOMER_ID, at=NOW)
        await repository.mark_cancelled("c1", at=NOW)
        return await repository.count_by_inviter(GUILD_ID)

    counts = run(tmp_path / "bot.db", scenario)

    assert sorted(counts, key=lambda c: c.member_id) == [
        InviterCounts(member_id=OTHER_INVITER_ID, waiting=1, joined=0, cancelled=0),
        InviterCounts(member_id=INVITER_ID, waiting=2, joined=1, cancelled=1),
    ]


def test_the_database_refuses_an_impossible_row(tmp_path):
    path = tmp_path / "bot.db"
    run(path, lambda repository: repository.add(invitation()))
    with sqlite3.connect(path) as db, pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE invitations SET status = 'joined'")  # joined, but with no closed_at


def test_records_who_was_given_the_community_builder_role_once(tmp_path):
    path = tmp_path / "bot.db"

    async def give(repository):
        await repository.add_community_builder(GUILD_ID, INVITER_ID, at=NOW)
        await repository.add_community_builder(GUILD_ID, INVITER_ID, at=NOW + timedelta(days=1))
        await repository.add_community_builder(99, OTHER_INVITER_ID, at=NOW)

    async def read(repository):
        return await repository.list_community_builders(GUILD_ID)

    run(path, give)
    # Kept when the bot restarts, and per server.
    assert run(path, read) == {INVITER_ID}
    with sqlite3.connect(path) as db:
        given_at = db.execute(
            "SELECT given_at FROM community_builders WHERE member_id = ?", (INVITER_ID,)
        ).fetchall()
    assert given_at == [("2026-12-14 12:00:00",)]  # the first time
