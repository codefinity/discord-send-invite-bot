"""Feature 4: a member cancels an invitation, and links deleted in Discord."""

import asyncio
from datetime import timedelta

import pytest

from bot.core.domain.errors import InvitationNotFound, InvitationNotWaiting, NotYourInvitation
from bot.core.domain.invitation import InvitationStatus
from bot.core.ports.driving.commands.invitations import CancelInvitationRequest
from bot.core.use_cases.commands.cancel_invitation import CancelInvitation
from bot.core.use_cases.commands.record_deleted_link import RecordDeletedLink
from tests.fakes import INVITER_ID, NEWCOMER_ID, NOW, OTHER_INVITER_ID, saved_invitation


def cancel(platform, repository, clock, code="abc", actor_id=INVITER_ID):
    use_case = CancelInvitation(platform=platform, repository=repository, clock=clock)
    asyncio.run(use_case.execute(CancelInvitationRequest(code=code, actor_id=actor_id)))


def record_deleted_link(repository, clock, code="abc"):
    return asyncio.run(RecordDeletedLink(repository=repository, clock=clock).execute(code))


# --- CancelInvitation ---------------------------------------------------------


def test_deletes_the_link_and_records_the_cancellation(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    clock.advance(timedelta(hours=2))

    cancel(platform, repository, clock)

    assert platform.deleted == ["abc"]
    invitation = repository.invitations["abc"]
    assert invitation.status is InvitationStatus.CANCELLED
    assert invitation.closed_at == NOW + timedelta(hours=2)


def test_refuses_an_unknown_invitation(platform, repository, clock):
    with pytest.raises(InvitationNotFound):
        cancel(platform, repository, clock, code="nope")


def test_refuses_anyone_but_the_inviter(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    with pytest.raises(NotYourInvitation):
        cancel(platform, repository, clock, actor_id=OTHER_INVITER_ID)
    assert platform.deleted == []
    assert repository.status_of("abc") is InvitationStatus.WAITING


@pytest.mark.parametrize("status", [InvitationStatus.JOINED, InvitationStatus.CANCELLED])
def test_refuses_an_invitation_that_is_no_longer_waiting(platform, repository, clock, status):
    saved_invitation(repository, platform, code="abc", status=status)
    with pytest.raises(InvitationNotWaiting) as refusal:
        cancel(platform, repository, clock)
    assert refusal.value.status is status
    assert platform.deleted == []


def test_refuses_an_expired_invitation(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    clock.advance(timedelta(days=7))
    with pytest.raises(InvitationNotWaiting) as refusal:
        cancel(platform, repository, clock)
    assert refusal.value.status is InvitationStatus.EXPIRED


def test_succeeds_when_the_deleted_link_was_recorded_first(platform, repository, clock):
    # Discord tells the bot about the deleted link (RecordDeletedLink, from
    # on_invite_delete) before CancelInvitation records the cancellation itself.
    saved_invitation(repository, platform, code="abc")
    platform.on_delete = lambda code: repository._close(
        code, status=InvitationStatus.CANCELLED, closed_at=NOW
    )
    cancel(platform, repository, clock)  # does not raise
    assert repository.status_of("abc") is InvitationStatus.CANCELLED


def test_refuses_when_someone_joined_just_before_the_link_was_deleted(platform, repository, clock):
    saved_invitation(repository, platform, code="abc")
    platform.on_delete = lambda code: repository._close(
        code, status=InvitationStatus.JOINED, joined_member_id=NEWCOMER_ID, closed_at=NOW
    )
    with pytest.raises(InvitationNotWaiting) as refusal:
        cancel(platform, repository, clock)
    assert refusal.value.status is InvitationStatus.JOINED


# --- RecordDeletedLink --------------------------------------------------------


def test_a_deleted_link_cancels_its_waiting_invitation(repository, clock):
    saved_invitation(repository, code="abc")
    assert record_deleted_link(repository, clock) is True
    assert repository.status_of("abc") is InvitationStatus.CANCELLED


def test_deleting_the_link_of_a_joined_invitation_changes_nothing(repository, clock):
    # The bot deletes the link itself as soon as someone joins with it.
    saved_invitation(repository, code="abc", status=InvitationStatus.JOINED, joined_member_id=NEWCOMER_ID)
    assert record_deleted_link(repository, clock) is False
    assert repository.status_of("abc") is InvitationStatus.JOINED


def test_an_expired_link_does_not_cancel_its_invitation(repository, clock):
    saved_invitation(repository, code="abc")
    clock.advance(timedelta(days=7))
    assert record_deleted_link(repository, clock) is False
    assert repository.status_of("abc") is InvitationStatus.WAITING  # shown as expired


def test_a_link_the_bot_did_not_make_is_ignored(repository, clock):
    assert record_deleted_link(repository, clock, code="someone-elses") is False
