"""Fake driven ports and a fake clock, for testing use cases without Discord or a database."""

import asyncio
import dataclasses
from datetime import UTC, datetime, timedelta

from bot.core.domain.invitation import Invitation, InvitationStatus
from bot.core.domain.leaderboard import InviterCounts
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.ports.driven.invite_platform import InviteLink, InvitePlatform
from bot.core.ports.driven.member_roles import MemberRoles

GUILD_ID = 1
OTHER_GUILD_ID = 2
INVITE_CHANNEL_ID = 10
OTHER_CHANNEL_ID = 11
INVITER_ID = 100
OTHER_INVITER_ID = 101
NEWCOMER_ID = 300
OTHER_NEWCOMER_ID = 301
COMMUNITY_BUILDER_ROLE_ID = 500
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self, now: datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, delta: timedelta) -> None:
        self.now += delta


class FakePlatform(InvitePlatform):
    """Discord's invite links as a dictionary: each link's channel, uses and expiry."""

    def __init__(self, clock: FakeClock) -> None:
        self._clock = clock
        self.links: dict[str, dict] = {}  # code -> {"channel_id", "uses", "expires_at"}
        self.deleted: list[str] = []
        self.uses_asked = 0  # how many times link_uses was called
        self.create_error: Exception | None = None
        self.delete_error: Exception | None = None
        self.on_delete = lambda code: None  # lets a test act while a link is deleted
        self.after_uses = lambda: None  # lets a test act once Discord has counted the uses
        self._last = 0

    async def create_link(self, *, channel_id, lifetime):
        if self.create_error is not None:
            raise self.create_error
        self._last += 1
        code = f"code{self._last}"
        expires_at = self._clock() + lifetime
        self.links[code] = {"channel_id": channel_id, "uses": 0, "expires_at": expires_at}
        return InviteLink(code=code, expires_at=expires_at)

    async def link_uses(self, channel_id):
        self.uses_asked += 1
        now = self._clock()
        # Discord answers with the links as they are when it gets the request...
        uses = {
            code: link["uses"]
            for code, link in self.links.items()
            if link["channel_id"] == channel_id and link["expires_at"] > now
        }
        self.after_uses()
        # ...and other events run while the answer is on its way.
        await asyncio.sleep(0)
        return uses

    async def delete_link(self, code):
        if self.delete_error is not None:
            raise self.delete_error
        self.deleted.append(code)
        self.links.pop(code, None)
        self.on_delete(code)

    def join_with(self, code: str) -> None:
        """Someone joins the server with the link."""
        self.links[code]["uses"] += 1


class FakeRoles(MemberRoles):
    """Discord's roles: who has been given which, and who is not in the server."""

    def __init__(self) -> None:
        self.given: list[tuple[int, int, int]] = []  # (guild_id, member_id, role_id), in order
        self.absent: set[int] = set()  # members who are not in the server
        self.error: Exception | None = None

    async def add_role(self, *, guild_id, member_id, role_id):
        if self.error is not None:
            raise self.error
        if member_id in self.absent:
            return False
        if (guild_id, member_id, role_id) not in self.given:
            self.given.append((guild_id, member_id, role_id))
        return True

    def members_given(self) -> list[int]:
        return [member_id for _, member_id, _ in self.given]


class FakeRepository(InvitationRepository):
    def __init__(self) -> None:
        self.invitations: dict[str, Invitation] = {}
        self.community_builders: dict[tuple[int, int], datetime] = {}  # (guild, member) -> given at
        self.add_error: Exception | None = None

    async def add(self, invitation):
        if self.add_error is not None:
            raise self.add_error
        assert invitation.code not in self.invitations
        self.invitations[invitation.code] = invitation

    async def get(self, code):
        return self.invitations.get(code)

    async def list_waiting(self, guild_id, *, expiring_after, inviter_id=None):
        return _newest_first(
            i
            for i in self.invitations.values()
            if i.guild_id == guild_id
            and i.status is InvitationStatus.WAITING
            and i.expires_at > expiring_after
            and (inviter_id is None or i.inviter_id == inviter_id)
        )

    async def list_sent_by(self, guild_id, inviter_id):
        return _newest_first(
            i for i in self.invitations.values() if i.guild_id == guild_id and i.inviter_id == inviter_id
        )

    async def count_by_inviter(self, guild_id):
        counts: dict[int, dict[InvitationStatus, int]] = {}
        for i in self.invitations.values():
            if i.guild_id == guild_id:
                member = counts.setdefault(i.inviter_id, dict.fromkeys(InvitationStatus, 0))
                member[i.status] += 1
        return [
            InviterCounts(
                member_id=member_id,
                waiting=c[InvitationStatus.WAITING],
                joined=c[InvitationStatus.JOINED],
                cancelled=c[InvitationStatus.CANCELLED],
            )
            for member_id, c in counts.items()
        ]

    async def mark_joined(self, code, *, member_id, at):
        return self._close(code, status=InvitationStatus.JOINED, joined_member_id=member_id, closed_at=at)

    async def mark_cancelled(self, code, *, at):
        return self._close(code, status=InvitationStatus.CANCELLED, closed_at=at)

    async def list_community_builders(self, guild_id):
        return {member_id for guild, member_id in self.community_builders if guild == guild_id}

    async def add_community_builder(self, guild_id, member_id, *, at):
        self.community_builders.setdefault((guild_id, member_id), at)

    def _close(self, code, **changes) -> bool:
        invitation = self.invitations.get(code)
        if invitation is None or invitation.status is not InvitationStatus.WAITING:
            return False
        self.invitations[code] = dataclasses.replace(invitation, **changes)
        return True

    def status_of(self, code: str) -> InvitationStatus:
        return self.invitations[code].status


def _newest_first(invitations) -> list[Invitation]:
    return sorted(invitations, key=lambda i: (-i.created_at.timestamp(), i.code))


def saved_invitation(
    repository: FakeRepository,
    platform: FakePlatform | None = None,
    *,
    code: str,
    inviter_id: int = INVITER_ID,
    guild_id: int = GUILD_ID,
    created_at: datetime = NOW,
    lifetime: timedelta = timedelta(days=7),
    status: InvitationStatus = InvitationStatus.WAITING,
    joined_member_id: int | None = None,
    invitee_name: str = "Sam",
) -> Invitation:
    """Set up an invitation in the database and, while it is waiting, its link in Discord."""
    invitation = Invitation(
        code=code,
        guild_id=guild_id,
        inviter_id=inviter_id,
        invitee_name=invitee_name,
        created_at=created_at,
        expires_at=created_at + lifetime,
        status=status,
        joined_member_id=joined_member_id,
        closed_at=None if status is InvitationStatus.WAITING else created_at + timedelta(hours=1),
    )
    repository.invitations[code] = invitation
    if platform is not None and status is InvitationStatus.WAITING:
        platform.links[code] = {
            "channel_id": INVITE_CHANNEL_ID,
            "uses": 0,
            "expires_at": invitation.expires_at,
        }
    return invitation
