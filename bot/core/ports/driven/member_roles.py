"""Port for giving members roles in Discord."""

from abc import ABC, abstractmethod


class RoleRefused(Exception):
    """Discord would not give the role: the bot is not allowed to, or the role does not exist.

    The message says which, for the log.
    """


class MemberRoles(ABC):
    @abstractmethod
    async def add_role(self, *, guild_id: int, member_id: int, role_id: int) -> bool:
        """Give a member a role. Does nothing if they already have it.

        Return False if the member is not in the server, because Discord can
        only give roles to members. Raises RoleRefused if the bot is not allowed
        to give the role, or the role does not exist.
        """
