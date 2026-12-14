"""Bring the invitations in line with Discord after the bot (re)connects."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime

from bot.core.domain.invitation import utc_now
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.ports.driven.invite_platform import InvitePlatform
from bot.core.ports.driven.member_roles import MemberRoles
from bot.core.ports.driving.commands.housekeeping import ReconcileInvitationsUseCase
from bot.core.use_cases.community_builders import award_community_builders
from bot.core.use_cases.used_links import check_links, close_used_invitation

log = logging.getLogger(__name__)


class ReconcileInvitations(ReconcileInvitationsUseCase):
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
        self._lock = lock  # shared with RecordJoin, so a join is not handled halfway through
        self._clock = clock

    async def execute(self, guild_id: int) -> None:
        async with self._lock:
            now = self._clock()
            check = await check_links(
                self._platform,
                self._repository,
                guild_id=guild_id,
                channel_id=self._invite_channel_id,
                expiring_after=now,
            )
            # Used while the bot was offline: it missed the join, so it cannot
            # tell who joined, but the invitation still counts for its inviter.
            for invitation in check.used:
                await self._carry_on(
                    invitation.code,
                    close_used_invitation(
                        self._platform, self._repository, invitation, member_id=None, at=now
                    ),
                )
            # Deleted while the bot was offline (expired links are not checked).
            for invitation in check.gone:
                await self._carry_on(
                    invitation.code, self._repository.mark_cancelled(invitation.code, at=now)
                )
            # Everyone who has earned the role and not been given it yet: joins
            # recorded above, joins from before the role was configured, and
            # members the bot could not give it to at the time.
            await award_community_builders(
                self._roles,
                self._repository,
                role_id=self._community_builder_role_id,
                guild_id=guild_id,
                at=now,
            )

    @staticmethod
    async def _carry_on(code: str, work: Awaitable[object]) -> None:
        """Run one invitation's change, logging a failure so the others are still made."""
        try:
            await work
        except Exception:
            log.exception("Could not reconcile invitation %s", code)
