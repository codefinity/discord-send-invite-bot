"""Query port for features 5 and 6: how many invitations each member has sent, and how many people joined."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class GetLeaderboardRequest:
    guild_id: int
    offset: int = 0
    limit: int = 10
    member_id: int | None = None
    """A member whose own place to return as well, wherever it is."""


@dataclass(frozen=True)
class LeaderboardEntry:
    rank: int  # members with the same numbers share a rank
    member_id: int
    sent: int  # invitations that were not cancelled
    joined: int  # people who joined with them


@dataclass(frozen=True)
class Leaderboard:
    entries: tuple[LeaderboardEntry, ...]  # the requested part, best first
    inviters: int  # how many members are ranked in all
    sent: int  # in the whole server
    joined: int  # in the whole server
    member: LeaderboardEntry | None  # the requested member's place, or None if they have sent none


class GetLeaderboardUseCase(ABC):
    @abstractmethod
    async def execute(self, request: GetLeaderboardRequest) -> Leaderboard:
        """Return members ranked by how many people joined with their invitations, then by how many they sent.

        Members who have sent no invitations, or only cancelled ones, are left out.
        """
