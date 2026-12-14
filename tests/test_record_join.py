"""Feature 6: recording who joined with an invitation, and reconciling after the bot was offline."""

import asyncio
from datetime import timedelta

import pytest

from bot.core.domain.invitation import InvitationStatus
from bot.core.ports.driving.commands.housekeeping import RecordedJoin, RecordJoinRequest
from bot.core.use_cases.commands.reconcile_invitations import ReconcileInvitations
from bot.core.use_cases.commands.record_join import RecordJoin
from bot.core.use_cases.commands.record_join.record_join import EXPIRY_GRACE
from tests.fakes import (
    GUILD_ID,
    INVITE_CHANNEL_ID,
    INVITER_ID,
    NEWCOMER_ID,
    NOW,
    OTHER_GUILD_ID,
    OTHER_INVITER_ID,
    OTHER_NEWCOMER_ID,
    FakeRoles,
    saved_invitation,
)


def record_join_use_case(platform, repository, clock, lock=None):
    return RecordJoin(
        platform=platform,
        repository=repository,
        roles=FakeRoles(),
        invite_channel_id=INVITE_CHANNEL_ID,
        community_builder_role_id=None,
        lock=lock or asyncio.Lock(),
        clock=clock,
    )


def record_join(platform, repository, clock, member_id=NEWCOMER_ID, guild_id=GUILD_ID):
    use_case = record_join_use_case(platform, repository, clock)
    return asyncio.run(use_case.execute(RecordJoinRequest(guild_id=guild_id, member_id=member_id)))


def reconcile(platform, repository, clock):
    use_case = ReconcileInvitations(
        platform=platform,
        repository=repository,
        roles=FakeRoles(),
        invite_channel_id=INVITE_CHANNEL_ID,
        community_builder_role_id=None,
        lock=asyncio.Lock(),
        clock=clock,
    )
    asyncio.run(use_case.execute(GUILD_ID))


# --- RecordJoin ---------------------------------------------------------------


def test_records_the_join_against_the_inviter_and_deletes_the_link(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    saved_invitation(repository, platform, code="other", inviter_id=OTHER_INVITER_ID)
    platform.join_with("abc")
    clock.advance(timedelta(hours=3))

    joined = record_join(platform, repository, clock)

    assert joined == RecordedJoin(member_id=NEWCOMER_ID, inviter_id=INVITER_ID, inviter_joined=1)
    invitation = repository.invitations["abc"]
    assert invitation.status is InvitationStatus.JOINED
    assert invitation.joined_member_id == NEWCOMER_ID
    assert invitation.closed_at == NOW + timedelta(hours=3)
    assert platform.deleted == ["abc"]
    assert repository.status_of("other") is InvitationStatus.WAITING


def test_counts_every_join_the_inviter_has_had(platform, repository, clock):
    saved_invitation(repository, code="before", status=InvitationStatus.JOINED, joined_member_id=1)
    saved_invitation(repository, code="cancelled", status=InvitationStatus.CANCELLED)
    saved_invitation(repository, platform, code="abc")
    platform.join_with("abc")

    assert record_join(platform, repository, clock).inviter_joined == 2


def test_a_member_who_joined_another_way_is_not_counted(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")  # nobody has used it

    assert record_join(platform, repository, clock) is None
    assert repository.status_of("abc") is InvitationStatus.WAITING
    assert platform.deleted == []


def test_does_not_ask_discord_when_no_invitation_is_waiting(platform, repository, clock):
    assert record_join(platform, repository, clock) is None
    assert platform.uses_asked == 0


def test_ignores_invitations_in_another_server(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    platform.join_with("abc")
    assert record_join(platform, repository, clock, guild_id=OTHER_GUILD_ID) is None
    assert repository.status_of("abc") is InvitationStatus.WAITING


def test_a_link_is_counted_only_once(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    platform.join_with("abc")
    record_join(platform, repository, clock)

    assert record_join(platform, repository, clock, member_id=OTHER_NEWCOMER_ID) is None
    assert repository.invitations["abc"].joined_member_id == NEWCOMER_ID


def test_a_join_handled_just_after_the_link_expired_still_counts(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    platform.join_with("abc")
    platform.links["abc"]["expires_at"] += EXPIRY_GRACE  # Discord still lists it.
    clock.advance(timedelta(days=7) + EXPIRY_GRACE / 2)

    assert record_join(platform, repository, clock) is not None


def test_when_two_links_were_used_both_count_for_someone_unknown(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    saved_invitation(repository, platform, code="xyz", inviter_id=OTHER_INVITER_ID)
    platform.join_with("abc")
    platform.join_with("xyz")

    assert record_join(platform, repository, clock) is None

    for code in ("abc", "xyz"):
        assert repository.status_of(code) is InvitationStatus.JOINED
        assert repository.invitations[code].joined_member_id is None
    assert sorted(platform.deleted) == ["abc", "xyz"]
    # The next member who joins is not confused by them.
    assert record_join(platform, repository, clock, member_id=OTHER_NEWCOMER_ID) is None


def test_two_members_joining_at_once_are_not_both_counted_for_one_link(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    platform.join_with("abc")
    use_case = record_join_use_case(platform, repository, clock)

    async def both_join():
        return await asyncio.gather(
            use_case.execute(RecordJoinRequest(guild_id=GUILD_ID, member_id=NEWCOMER_ID)),
            use_case.execute(RecordJoinRequest(guild_id=GUILD_ID, member_id=OTHER_NEWCOMER_ID)),
        )

    first, second = asyncio.run(both_join())
    assert first is not None and first.member_id == NEWCOMER_ID
    assert second is None


def test_a_member_who_joins_while_another_join_is_handled_is_still_counted(platform, repository, clock):
    # NEWCOMER_ID joins with abc. While the bot is asking Discord about the
    # links, OTHER_NEWCOMER_ID joins with xyz. Unless their joins are handled
    # one after the other, the second sees both links used and cannot tell
    # which was theirs.
    saved_invitation(repository, platform, code="abc")
    saved_invitation(repository, platform, code="xyz", inviter_id=OTHER_INVITER_ID)
    platform.join_with("abc")
    second_join = iter([lambda: platform.join_with("xyz")])
    platform.after_uses = lambda: next(second_join, lambda: None)()
    use_case = record_join_use_case(platform, repository, clock)

    async def both_join():
        return await asyncio.gather(
            use_case.execute(RecordJoinRequest(guild_id=GUILD_ID, member_id=NEWCOMER_ID)),
            use_case.execute(RecordJoinRequest(guild_id=GUILD_ID, member_id=OTHER_NEWCOMER_ID)),
        )

    first, second = asyncio.run(both_join())
    assert (first.member_id, first.inviter_id) == (NEWCOMER_ID, INVITER_ID)
    assert (second.member_id, second.inviter_id) == (OTHER_NEWCOMER_ID, OTHER_INVITER_ID)


def test_a_link_that_cannot_be_deleted_still_records_the_join(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    platform.join_with("abc")
    platform.delete_error = RuntimeError("Missing Permissions")

    assert record_join(platform, repository, clock) is not None
    assert repository.status_of("abc") is InvitationStatus.JOINED


# --- ReconcileInvitations -----------------------------------------------------


def test_a_link_used_while_offline_counts_for_someone_unknown(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    platform.join_with("abc")

    reconcile(platform, repository, clock)

    invitation = repository.invitations["abc"]
    assert invitation.status is InvitationStatus.JOINED
    assert invitation.joined_member_id is None
    assert platform.deleted == ["abc"]


def test_an_invitation_whose_link_was_deleted_while_offline_is_cancelled(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    del platform.links["abc"]

    reconcile(platform, repository, clock)

    assert repository.status_of("abc") is InvitationStatus.CANCELLED


def test_reconcile_leaves_unused_and_expired_invitations_alone(platform, repository, clock):
    saved_invitation(repository, platform, code="unused")
    saved_invitation(repository, platform, code="expired", created_at=NOW - timedelta(days=8))

    reconcile(platform, repository, clock)

    assert repository.status_of("unused") is InvitationStatus.WAITING
    assert repository.status_of("expired") is InvitationStatus.WAITING  # shown as expired
    assert platform.deleted == []


@pytest.mark.parametrize("status", [InvitationStatus.JOINED, InvitationStatus.CANCELLED])
def test_reconcile_leaves_closed_invitations_alone(platform, repository, clock, status):
    saved_invitation(repository, code="abc", status=status)
    reconcile(platform, repository, clock)
    assert repository.status_of("abc") is status
