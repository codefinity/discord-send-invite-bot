"""How members are counted and ranked by the invitations they have sent."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class InviterCounts:
    """How many of a member's invitations are in each stored state."""

    member_id: int
    waiting: int  # as stored, so expired invitations are included: they were sent too
    joined: int
    cancelled: int

    @property
    def sent(self) -> int:
        """The invitations that count as sent: every one that was not cancelled.

        The same rule as InvitationStatus.counts_as_sent.
        """
        return self.waiting + self.joined


@dataclass(frozen=True)
class RankedInviter:
    rank: int
    counts: InviterCounts


def rank_inviters(counts: Iterable[InviterCounts]) -> list[RankedInviter]:
    """Rank members by how many people joined with their invitations, then by how many they sent.

    Members with the same numbers share a rank (1, 2, 2, 4), and are listed by
    ID so the order stays the same. Members who have sent none (every one they
    made was cancelled) are left out.
    """
    inviters = sorted(
        (c for c in counts if c.sent > 0),
        key=lambda c: (-c.joined, -c.sent, c.member_id),
    )
    ranked: list[RankedInviter] = []
    for position, inviter in enumerate(inviters, start=1):
        previous = ranked[-1] if ranked else None
        tied = previous is not None and (previous.counts.joined, previous.counts.sent) == (
            inviter.joined,
            inviter.sent,
        )
        ranked.append(RankedInviter(rank=previous.rank if tied else position, counts=inviter))
    return ranked
