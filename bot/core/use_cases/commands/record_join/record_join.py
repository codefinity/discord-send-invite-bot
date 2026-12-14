"""Feature 6: when a member joins the server, record the join against the member who invited them."""

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from bot.core.domain.invitation import InvitationStatus, utc_now
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.ports.driven.invite_platform import InvitePlatform
from bot.core.ports.driven.member_roles import MemberRoles
from bot.core.ports.driving.commands.housekeeping import (
    RecordedJoin,
    RecordJoinRequest,
    RecordJoinUseCase,
)
from bot.core.use_cases.community_builders import award_community_builders
from bot.core.use_cases.used_links import check_links, close_used_invitation

log = logging.getLogger(__name__)

# A member may join a moment before their link expires, and be handled a moment
# after. Links that expired this recently are still checked.
EXPIRY_GRACE = timedelta(minutes=1)


class RecordJoin(RecordJoinUseCase):
    def __init__(
        self,
        *,
        platform: InvitePlatform,
        repository: InvitationRepository,
        roles: MemberRoles,
        invite_channel_id: int,
        community_builder_role_id: int | None,
        lock: asyncio.Lock,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._platform = platform
        self._repository = repository
        self._roles = roles
        self._invite_channel_id = invite_channel_id
        self._community_builder_role_id = community_builder_role_id  # None: nobody is given it
        # Joins are handled one at a time (and not during ReconcileInvitations,
        # which shares the lock). Otherwise a member who joins while another's
        # join is being handled would see the other's used link as well as
        # their own, and the bot could not tell which was theirs.
        self._lock = lock
        self._clock = clock

    async def execute(self, request: RecordJoinRequest) -> RecordedJoin | None:
        async with self._lock:
            now = self._clock()
            check = await check_links(
                self._platform,
                self._repository,
                guild_id=request.guild_id,
                channel_id=self._invite_channel_id,
                expiring_after=now - EXPIRY_GRACE,
            )
            if not check.used:
                return None  # They joined some other way, such as with a link an admin made.

            if len(check.used) > 1:
                # Several links were used before this join was handled, so the
                # bot cannot tell which one this member used. Each still counts
                # for its inviter; only who joined with it is unknown. Leaving
                # them waiting would make every later join just as unclear.
                log.warning(
                    "%d invitation links were used at once; member %s joined with one of them",
                    len(check.used),
                    request.member_id,
                )
                for invitation in check.used:
                    await close_used_invitation(
                        self._platform, self._repository, invitation, member_id=None, at=now
                    )
                await self._award(request.guild_id, {i.inviter_id for i in check.used}, now)
                return None

            [invitation] = check.used
            if not await close_used_invitation(
                self._platform, self._repository, invitation, member_id=request.member_id, at=now
            ):
                return None  # Cancelled in the meantime.

            sent = await self._repository.list_sent_by(request.guild_id, invitation.inviter_id)
            awarded = await self._award(request.guild_id, {invitation.inviter_id}, now)
            return RecordedJoin(
                member_id=request.member_id,
                inviter_id=invitation.inviter_id,
                inviter_joined=sum(1 for i in sent if i.status is InvitationStatus.JOINED),
                became_community_builder=invitation.inviter_id in awarded,
            )

    async def _award(self, guild_id: int, inviter_ids: set[int], now: datetime) -> set[int]:
        """Give the Community Builder role to those of the inviters who have just earned it."""
        return await award_community_builders(
            self._roles,
            self._repository,
            role_id=self._community_builder_role_id,
            guild_id=guild_id,
            at=now,
            only=inviter_ids,
        )
