"""Feature 2: sending an invitation, and the checks before the popup opens."""

import asyncio
from datetime import timedelta

import pytest

from bot.core.domain.errors import (
    InvalidInviteeName,
    NotInInviteChannel,
    ServerInviteLimitReached,
    TooManyWaitingInvitations,
)
from bot.core.domain.invitation import (
    INVITATION_LIFETIME,
    MAX_WAITING_INVITATIONS,
    Invitation,
    InvitationStatus,
)
from bot.core.ports.driving.commands.invitations import SendInvitationRequest, SentInvitation
from bot.core.ports.driving.queries.invitations import GetInviteAllowanceRequest, InviteAllowance
from bot.core.use_cases.commands.send_invitation import SendInvitation
from bot.core.use_cases.queries.get_invite_allowance import GetInviteAllowance
from tests.fakes import (
    GUILD_ID,
    INVITE_CHANNEL_ID,
    INVITER_ID,
    NOW,
    OTHER_CHANNEL_ID,
    OTHER_INVITER_ID,
    saved_invitation,
)


def send(platform, repository, clock, *, name="Sam", channel_id=INVITE_CHANNEL_ID, inviter_id=INVITER_ID):
    use_case = SendInvitation(
        platform=platform, repository=repository, invite_channel_id=INVITE_CHANNEL_ID, clock=clock
    )
    request = SendInvitationRequest(
        guild_id=GUILD_ID, channel_id=channel_id, inviter_id=inviter_id, invitee_name=name
    )
    return asyncio.run(use_case.execute(request))


def allowance(repository, clock, *, channel_id=INVITE_CHANNEL_ID):
    use_case = GetInviteAllowance(repository=repository, invite_channel_id=INVITE_CHANNEL_ID, clock=clock)
    request = GetInviteAllowanceRequest(guild_id=GUILD_ID, channel_id=channel_id, member_id=INVITER_ID)
    return asyncio.run(use_case.execute(request))


def fill_up(repository, platform=None, *, inviter_id=INVITER_ID):
    """Give the member as many waiting invitations as they may have."""
    for n in range(MAX_WAITING_INVITATIONS):
        saved_invitation(repository, platform, code=f"full{n}", inviter_id=inviter_id)


# --- SendInvitation -----------------------------------------------------------


def test_creates_a_link_to_the_invite_channel_and_records_the_invitation(platform, repository, clock):
    sent = send(platform, repository, clock, name="  Sam  from work ")

    [code] = platform.links
    expires_at = NOW + INVITATION_LIFETIME
    assert platform.links[code]["channel_id"] == INVITE_CHANNEL_ID
    assert sent == SentInvitation(code=code, invitee_name="Sam from work", expires_at=expires_at)
    assert repository.invitations == {
        code: Invitation(
            code=code,
            guild_id=GUILD_ID,
            inviter_id=INVITER_ID,
            invitee_name="Sam from work",
            created_at=NOW,
            expires_at=expires_at,
            status=InvitationStatus.WAITING,
        )
    }


def test_each_invitation_gets_its_own_link(platform, repository, clock):
    first = send(platform, repository, clock, name="Sam")
    second = send(platform, repository, clock, name="Sam")
    assert first.code != second.code
    assert len(repository.invitations) == 2


def test_refuses_outside_the_invite_channel_and_creates_nothing(platform, repository, clock):
    with pytest.raises(NotInInviteChannel) as refusal:
        send(platform, repository, clock, channel_id=OTHER_CHANNEL_ID)
    assert refusal.value.invite_channel_id == INVITE_CHANNEL_ID
    assert platform.links == {}
    assert repository.invitations == {}


def test_refuses_a_blank_name_and_creates_nothing(platform, repository, clock):
    with pytest.raises(InvalidInviteeName):
        send(platform, repository, clock, name="   ")
    assert platform.links == {}


def test_refuses_a_member_with_the_most_invitations_waiting(platform, repository, clock):
    fill_up(repository, platform)
    with pytest.raises(TooManyWaitingInvitations) as refusal:
        send(platform, repository, clock)
    assert refusal.value.limit == MAX_WAITING_INVITATIONS
    assert len(platform.links) == MAX_WAITING_INVITATIONS  # No new link.


def test_another_members_invitations_do_not_count_towards_the_limit(platform, repository, clock):
    fill_up(repository, platform, inviter_id=OTHER_INVITER_ID)
    send(platform, repository, clock)


@pytest.mark.parametrize("status", [InvitationStatus.JOINED, InvitationStatus.CANCELLED])
def test_joined_and_cancelled_invitations_do_not_count_towards_the_limit(platform, repository, clock, status):
    for n in range(MAX_WAITING_INVITATIONS):
        saved_invitation(repository, code=f"old{n}", status=status)
    send(platform, repository, clock)


def test_expired_invitations_do_not_count_towards_the_limit(platform, repository, clock):
    fill_up(repository)
    clock.advance(INVITATION_LIFETIME)
    send(platform, repository, clock)


def test_deletes_the_link_if_the_invitation_cannot_be_saved(platform, repository, clock):
    repository.add_error = RuntimeError("database is locked")
    with pytest.raises(RuntimeError):
        send(platform, repository, clock)
    assert platform.links == {}
    assert len(platform.deleted) == 1


def test_saves_nothing_when_discord_allows_no_more_links(platform, repository, clock):
    platform.create_error = ServerInviteLimitReached()
    with pytest.raises(ServerInviteLimitReached):
        send(platform, repository, clock)
    assert repository.invitations == {}


# --- GetInviteAllowance -------------------------------------------------------


def test_allowance_says_how_many_invitations_are_waiting(repository, clock):
    saved_invitation(repository, code="a")
    saved_invitation(repository, code="b")
    saved_invitation(repository, code="old", created_at=NOW - timedelta(days=8))  # expired
    assert allowance(repository, clock) == InviteAllowance(waiting=2, limit=MAX_WAITING_INVITATIONS)


def test_allowance_refuses_like_send_invitation(platform, repository, clock):
    with pytest.raises(NotInInviteChannel):
        allowance(repository, clock, channel_id=OTHER_CHANNEL_ID)
    fill_up(repository)
    with pytest.raises(TooManyWaitingInvitations):
        allowance(repository, clock)
