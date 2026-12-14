"""The Community Builder role: given to a member once more than 20 people have joined with their invitations."""

import asyncio
import logging

import pytest

from bot.core.domain.community_builder import COMMUNITY_BUILDER_THRESHOLD, earns_community_builder
from bot.core.domain.invitation import InvitationStatus
from bot.core.ports.driven.member_roles import RoleRefused
from bot.core.ports.driving.commands.housekeeping import RecordJoinRequest
from bot.core.use_cases.commands.reconcile_invitations import ReconcileInvitations
from bot.core.use_cases.commands.record_join import RecordJoin
from tests.fakes import (
    COMMUNITY_BUILDER_ROLE_ID,
    GUILD_ID,
    INVITE_CHANNEL_ID,
    INVITER_ID,
    NEWCOMER_ID,
    NOW,
    OTHER_GUILD_ID,
    OTHER_INVITER_ID,
    saved_invitation,
)


def joined_before(repository, count, *, inviter_id=INVITER_ID, guild_id=GUILD_ID):
    """Set up `count` invitations from the inviter that people have already joined with."""
    for n in range(count):
        saved_invitation(
            repository,
            code=f"old-{guild_id}-{inviter_id}-{n}",
            inviter_id=inviter_id,
            guild_id=guild_id,
            status=InvitationStatus.JOINED,
            joined_member_id=1000 + n,
        )


def someone_joins_with_a_new_invitation(platform, repository, *, code="abc", inviter_id=INVITER_ID):
    saved_invitation(repository, platform, code=code, inviter_id=inviter_id)
    platform.join_with(code)


def record_join(platform, repository, roles, clock, *, role_id=COMMUNITY_BUILDER_ROLE_ID):
    use_case = RecordJoin(
        platform=platform,
        repository=repository,
        roles=roles,
        invite_channel_id=INVITE_CHANNEL_ID,
        community_builder_role_id=role_id,
        lock=asyncio.Lock(),
        clock=clock,
    )
    return asyncio.run(use_case.execute(RecordJoinRequest(guild_id=GUILD_ID, member_id=NEWCOMER_ID)))


def reconcile(platform, repository, roles, clock, *, role_id=COMMUNITY_BUILDER_ROLE_ID):
    use_case = ReconcileInvitations(
        platform=platform,
        repository=repository,
        roles=roles,
        invite_channel_id=INVITE_CHANNEL_ID,
        community_builder_role_id=role_id,
        lock=asyncio.Lock(),
        clock=clock,
    )
    asyncio.run(use_case.execute(GUILD_ID))


# --- The rule -----------------------------------------------------------------


def test_more_than_20_joins_earns_the_role():
    assert COMMUNITY_BUILDER_THRESHOLD == 20
    assert not earns_community_builder(20)
    assert earns_community_builder(21)


# --- When a member joins ------------------------------------------------------


def test_the_21st_join_gives_the_inviter_the_role(platform, repository, roles, clock):
    joined_before(repository, 20)
    someone_joins_with_a_new_invitation(platform, repository)

    joined = record_join(platform, repository, roles, clock)

    assert joined.inviter_joined == 21
    assert joined.became_community_builder
    assert roles.given == [(GUILD_ID, INVITER_ID, COMMUNITY_BUILDER_ROLE_ID)]
    assert repository.community_builders == {(GUILD_ID, INVITER_ID): NOW}


def test_the_20th_join_does_not(platform, repository, roles, clock):
    joined_before(repository, 19)
    saved_invitation(repository, code="cancelled", status=InvitationStatus.CANCELLED)
    saved_invitation(repository, platform, code="waiting")
    someone_joins_with_a_new_invitation(platform, repository)

    joined = record_join(platform, repository, roles, clock)

    assert joined.inviter_joined == 20
    assert not joined.became_community_builder
    assert roles.given == []
    assert repository.community_builders == {}


def test_the_role_is_given_only_once(platform, repository, roles, clock):
    # An admin took the role away after the bot gave it: it stays away.
    joined_before(repository, 21)
    repository.community_builders[(GUILD_ID, INVITER_ID)] = NOW
    someone_joins_with_a_new_invitation(platform, repository)

    joined = record_join(platform, repository, roles, clock)

    assert joined.inviter_joined == 22
    assert not joined.became_community_builder
    assert roles.given == []


def test_nobody_is_given_a_role_when_none_is_configured(platform, repository, roles, clock):
    joined_before(repository, 20)
    someone_joins_with_a_new_invitation(platform, repository)

    joined = record_join(platform, repository, roles, clock, role_id=None)

    assert not joined.became_community_builder
    assert roles.given == []
    assert repository.community_builders == {}


def test_a_join_gives_the_role_only_to_its_inviter(platform, repository, roles, clock):
    # Others who earned it while the bot couldn't give it get it at the next start-up.
    joined_before(repository, 20)
    joined_before(repository, 25, inviter_id=OTHER_INVITER_ID)
    someone_joins_with_a_new_invitation(platform, repository)

    record_join(platform, repository, roles, clock)

    assert roles.members_given() == [INVITER_ID]


def test_an_inviter_who_left_the_server_is_not_recorded_as_given_it(platform, repository, roles, clock):
    joined_before(repository, 20)
    someone_joins_with_a_new_invitation(platform, repository)
    roles.absent.add(INVITER_ID)

    joined = record_join(platform, repository, roles, clock)

    assert joined.inviter_joined == 21
    assert not joined.became_community_builder
    assert repository.community_builders == {}


@pytest.mark.parametrize("error", [RoleRefused("Discord refused"), RuntimeError("Discord is down")])
def test_a_role_that_cannot_be_given_does_not_lose_the_join(platform, repository, roles, clock, error):
    joined_before(repository, 20)
    someone_joins_with_a_new_invitation(platform, repository)
    roles.error = error

    joined = record_join(platform, repository, roles, clock)

    assert joined.inviter_joined == 21
    assert not joined.became_community_builder
    assert repository.status_of("abc") is InvitationStatus.JOINED
    assert repository.community_builders == {}  # so the bot tries again


def test_a_refused_role_is_logged_in_one_line(platform, repository, roles, clock, caplog):
    joined_before(repository, 20)
    someone_joins_with_a_new_invitation(platform, repository)
    roles.error = RoleRefused("the bot needs Manage Roles")

    with caplog.at_level(logging.ERROR):
        record_join(platform, repository, roles, clock)

    [record] = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert "the bot needs Manage Roles" in record.getMessage()
    assert record.exc_info is None


def test_a_database_failure_does_not_lose_the_join(platform, repository, roles, clock):
    joined_before(repository, 20)
    someone_joins_with_a_new_invitation(platform, repository)

    async def broken(guild_id):
        raise RuntimeError("database is locked")

    repository.list_community_builders = broken

    joined = record_join(platform, repository, roles, clock)

    assert joined.inviter_joined == 21
    assert not joined.became_community_builder


def test_joins_the_bot_cannot_attribute_still_earn_the_role(platform, repository, roles, clock):
    # Two links used at once: nobody knows who joined with which, but each
    # counts for its inviter.
    joined_before(repository, 20)
    someone_joins_with_a_new_invitation(platform, repository, code="abc")
    someone_joins_with_a_new_invitation(platform, repository, code="xyz", inviter_id=OTHER_INVITER_ID)

    assert record_join(platform, repository, roles, clock) is None

    assert roles.members_given() == [INVITER_ID]
    assert set(repository.community_builders) == {(GUILD_ID, INVITER_ID)}


# --- When the bot starts ------------------------------------------------------


def test_start_up_gives_the_role_to_everyone_who_earned_it(platform, repository, roles, clock):
    # They earned it before the role was configured, or while the bot couldn't give it.
    joined_before(repository, 21)
    joined_before(repository, 30, inviter_id=OTHER_INVITER_ID)
    joined_before(repository, 20, inviter_id=102)
    joined_before(repository, 40, inviter_id=103, guild_id=OTHER_GUILD_ID)

    reconcile(platform, repository, roles, clock)

    assert sorted(roles.members_given()) == [INVITER_ID, OTHER_INVITER_ID]
    assert set(repository.community_builders) == {(GUILD_ID, INVITER_ID), (GUILD_ID, OTHER_INVITER_ID)}


def test_start_up_counts_joins_made_while_the_bot_was_offline(platform, repository, roles, clock):
    joined_before(repository, 20)
    someone_joins_with_a_new_invitation(platform, repository)

    reconcile(platform, repository, roles, clock)

    assert roles.members_given() == [INVITER_ID]


def test_start_up_does_not_give_the_role_again(platform, repository, roles, clock):
    joined_before(repository, 21)
    repository.community_builders[(GUILD_ID, INVITER_ID)] = NOW

    reconcile(platform, repository, roles, clock)

    assert roles.given == []


def test_start_up_tries_again_for_a_member_it_could_not_give_it_to(platform, repository, roles, clock):
    joined_before(repository, 21)
    roles.absent.add(INVITER_ID)
    reconcile(platform, repository, roles, clock)
    assert repository.community_builders == {}

    roles.absent.clear()  # They came back.
    reconcile(platform, repository, roles, clock)

    assert roles.members_given() == [INVITER_ID]
    assert set(repository.community_builders) == {(GUILD_ID, INVITER_ID)}


def test_start_up_gives_no_role_when_none_is_configured(platform, repository, roles, clock):
    joined_before(repository, 21)

    reconcile(platform, repository, roles, clock, role_id=None)

    assert roles.given == []
