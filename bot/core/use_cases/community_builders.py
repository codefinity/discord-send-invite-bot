"""Give the Community Builder role to the members who have earned it (shared by RecordJoin and ReconcileInvitations).

The bot gives the role once, and records that it did. So it does not give it
back to a member an admin took it from, and a member who could not be given it
(because they had left the server, or Discord refused) is tried again later.
"""

import logging
from collections.abc import Collection
from datetime import datetime

from bot.core.domain.community_builder import earns_community_builder
from bot.core.ports.driven.invitation_repository import InvitationRepository
from bot.core.ports.driven.member_roles import MemberRoles, RoleRefused

log = logging.getLogger(__name__)


async def award_community_builders(
    roles: MemberRoles,
    repository: InvitationRepository,
    *,
    role_id: int | None,
    guild_id: int,
    at: datetime,
    only: Collection[int] | None = None,
) -> set[int]:
    """Give the role to each member who has earned it and has not been given it yet.

    `only` limits this to those members. Does nothing if no role is configured
    (role_id is None). Returns the members who were given the role. Never
    raises: a failure is logged, and the member is tried again next time.
    """
    if role_id is None:
        return set()
    try:
        given_before = await repository.list_community_builders(guild_id)
        earned = sorted(
            counts.member_id
            for counts in await repository.count_by_inviter(guild_id)
            if earns_community_builder(counts.joined)
            and counts.member_id not in given_before
            and (only is None or counts.member_id in only)
        )
    except Exception:
        log.exception("Could not check who has earned the Community Builder role")
        return set()

    given: set[int] = set()
    for member_id in earned:
        try:
            if not await roles.add_role(guild_id=guild_id, member_id=member_id, role_id=role_id):
                log.info(
                    "Member %s has earned the Community Builder role but is not in the server",
                    member_id,
                )
                continue
            # Given, then recorded: if recording fails, the member already has
            # the role, and giving it again next time changes nothing.
            await repository.add_community_builder(guild_id, member_id, at=at)
        except RoleRefused as refusal:
            log.error("Could not give member %s the Community Builder role: %s", member_id, refusal)
            continue
        except Exception:
            log.exception("Could not give member %s the Community Builder role", member_id)
            continue
        log.info("Gave member %s the Community Builder role", member_id)
        given.add(member_id)
    return given
