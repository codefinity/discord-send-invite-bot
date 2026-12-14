"""The use cases the Discord adapter calls, each typed by its driving port.

main.py builds the implementations and hands them to the client. Commands
change something; queries only read.
"""

from dataclasses import dataclass

from bot.core.ports.driving.commands.housekeeping import (
    ReconcileInvitationsUseCase,
    RecordDeletedLinkUseCase,
    RecordJoinUseCase,
)
from bot.core.ports.driving.commands.invitations import (
    CancelInvitationUseCase,
    SendInvitationUseCase,
)
from bot.core.ports.driving.queries.invitations import (
    GetInviteAllowanceUseCase,
    ListMyInvitationsUseCase,
)
from bot.core.ports.driving.queries.leaderboard import GetLeaderboardUseCase


@dataclass(frozen=True)
class UseCases:
    # --- Commands ---
    # Features 2 and 4
    send_invitation: SendInvitationUseCase
    cancel_invitation: CancelInvitationUseCase  # from My invitations
    # Feature 6 and other housekeeping
    record_join: RecordJoinUseCase
    record_deleted_link: RecordDeletedLinkUseCase
    reconcile_invitations: ReconcileInvitationsUseCase

    # --- Queries ---
    get_invite_allowance: GetInviteAllowanceUseCase  # before the Send an invitation popup opens
    list_my_invitations: ListMyInvitationsUseCase  # My invitations
    get_leaderboard: GetLeaderboardUseCase  # the panel and Leaderboard
