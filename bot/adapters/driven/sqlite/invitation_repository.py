"""Stores invitations, and who was given the Community Builder role, in SQLite (driven adapter for the InvitationRepository port)."""

from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self

import aiosqlite

from bot.core.domain.invitation import Invitation, InvitationStatus
from bot.core.domain.leaderboard import InviterCounts
from bot.core.ports.driven.invitation_repository import InvitationRepository

SCHEMA_PATH = Path(__file__).with_name("dbscript.sql")

# Column order matches Invitation's fields.
_COLUMNS = (
    "code, guild_id, inviter_id, invitee_name, created_at, expires_at,"
    " status, joined_member_id, closed_at"
)

# The format of SQL's CURRENT_TIMESTAMP, in UTC. Every timestamp is stored in
# it, so that they compare correctly as text (see dbscript.sql).
_TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


def _to_db(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime(_TIMESTAMP_FORMAT)


def _from_db(text: str | None) -> datetime | None:
    if text is None:
        return None
    return datetime.strptime(text, _TIMESTAMP_FORMAT).replace(tzinfo=UTC)


def _invitation(row: Iterable[Any]) -> Invitation:
    code, guild_id, inviter_id, invitee_name, created_at, expires_at, status, joined, closed_at = row
    return Invitation(
        code=code,
        guild_id=guild_id,
        inviter_id=inviter_id,
        invitee_name=invitee_name,
        created_at=_from_db(created_at),
        expires_at=_from_db(expires_at),
        status=InvitationStatus(status),
        joined_member_id=joined,
        closed_at=_from_db(closed_at),
    )


class SqliteInvitationRepository(InvitationRepository):
    def __init__(self, connection: aiosqlite.Connection) -> None:
        self._db = connection

    @classmethod
    async def open(cls, path: Path | str) -> Self:
        """Open the database file, creating it and its tables if they don't exist."""
        connection = await aiosqlite.connect(path)
        try:
            await connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        except BaseException:
            await connection.close()
            raise
        return cls(connection)

    async def close(self) -> None:
        await self._db.close()

    async def add(self, invitation: Invitation) -> None:
        await self._db.execute(
            "INSERT INTO invitations"
            " (code, guild_id, inviter_id, invitee_name, created_at, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                invitation.code,
                invitation.guild_id,
                invitation.inviter_id,
                invitation.invitee_name,
                _to_db(invitation.created_at),
                _to_db(invitation.expires_at),
            ),
        )
        await self._db.commit()

    async def get(self, code: str) -> Invitation | None:
        async with self._db.execute(
            f"SELECT {_COLUMNS} FROM invitations WHERE code = ?", (code,)
        ) as cursor:
            row = await cursor.fetchone()
        return _invitation(row) if row is not None else None

    async def list_waiting(
        self, guild_id: int, *, expiring_after: datetime, inviter_id: int | None = None
    ) -> list[Invitation]:
        # Uses the partial index ix_invitations_waiting.
        sql = (
            f"SELECT {_COLUMNS} FROM invitations"
            " WHERE guild_id = ? AND status = 'waiting' AND expires_at > ?"
        )
        parameters: list[Any] = [guild_id, _to_db(expiring_after)]
        if inviter_id is not None:
            sql += " AND inviter_id = ?"
            parameters.append(inviter_id)
        return await self._fetch_all(sql + " ORDER BY created_at DESC, code", parameters)

    async def list_sent_by(self, guild_id: int, inviter_id: int) -> list[Invitation]:
        return await self._fetch_all(
            f"SELECT {_COLUMNS} FROM invitations"
            " WHERE guild_id = ? AND inviter_id = ?"
            " ORDER BY created_at DESC, code",
            (guild_id, inviter_id),
        )

    async def count_by_inviter(self, guild_id: int) -> list[InviterCounts]:
        async with self._db.execute(
            "SELECT inviter_id,"
            " SUM(CASE WHEN status = 'waiting' THEN 1 ELSE 0 END),"
            " SUM(CASE WHEN status = 'joined' THEN 1 ELSE 0 END),"
            " SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END)"
            " FROM invitations WHERE guild_id = ? GROUP BY inviter_id",
            (guild_id,),
        ) as cursor:
            rows = await cursor.fetchall()
        return [
            InviterCounts(member_id=member_id, waiting=waiting, joined=joined, cancelled=cancelled)
            for member_id, waiting, joined, cancelled in rows
        ]

    async def mark_joined(self, code: str, *, member_id: int | None, at: datetime) -> bool:
        return await self._close(
            "UPDATE invitations SET status = 'joined', joined_member_id = ?, closed_at = ?"
            " WHERE code = ? AND status = 'waiting'",
            (member_id, _to_db(at), code),
        )

    async def mark_cancelled(self, code: str, *, at: datetime) -> bool:
        return await self._close(
            "UPDATE invitations SET status = 'cancelled', closed_at = ?"
            " WHERE code = ? AND status = 'waiting'",
            (_to_db(at), code),
        )

    async def list_community_builders(self, guild_id: int) -> set[int]:
        async with self._db.execute(
            "SELECT member_id FROM community_builders WHERE guild_id = ?", (guild_id,)
        ) as cursor:
            rows = await cursor.fetchall()
        return {member_id for (member_id,) in rows}

    async def add_community_builder(self, guild_id: int, member_id: int, *, at: datetime) -> None:
        await self._db.execute(
            "INSERT INTO community_builders (guild_id, member_id, given_at) VALUES (?, ?, ?)"
            " ON CONFLICT (guild_id, member_id) DO NOTHING",
            (guild_id, member_id, _to_db(at)),
        )
        await self._db.commit()

    async def _close(self, sql: str, parameters: Iterable[Any]) -> bool:
        """Run an UPDATE that only changes a waiting invitation, and return whether it did."""
        async with self._db.execute(sql, parameters) as cursor:
            changed = cursor.rowcount > 0
        await self._db.commit()
        return changed

    async def _fetch_all(self, sql: str, parameters: Iterable[Any]) -> list[Invitation]:
        async with self._db.execute(sql, parameters) as cursor:
            rows = await cursor.fetchall()
        return [_invitation(row) for row in rows]
