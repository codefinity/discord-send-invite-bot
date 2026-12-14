-- Database schema for the invite bot (SQLite).
--
-- Running this script again is harmless: every statement uses IF NOT EXISTS,
-- so the bot can run it each time it starts.
--
-- Discord IDs (snowflakes) are stored as BIGINT. They fit in a signed 64-bit
-- integer, which is what both SQLite and Postgres use for BIGINT.
--
-- Timestamps are UTC, written by the bot as text in the format of SQL's
-- CURRENT_TIMESTAMP ('2026-12-14 18:30:00'). SQLite compares them as text,
-- which works because every one has that format; Postgres reads them as
-- TIMESTAMP.
--
-- The statements are written so that Postgres also accepts them, to make a
-- Postgres repository easier to add.

-- One row for each invitation a member sent: a personal invite link for one
-- person. Rows are kept for good, as the record of who invited whom.
--
-- status is 'waiting' until someone joins with the link ('joined') or it is
-- cancelled ('cancelled'). An expired invitation stays 'waiting': whether it
-- has expired depends on the time, so the bot works it out from expires_at
-- (Invitation.status_at) instead of storing it.
CREATE TABLE IF NOT EXISTS invitations (
    -- The invite link's code: the link is https://discord.gg/<code>.
    code              TEXT      NOT NULL PRIMARY KEY,
    guild_id          BIGINT    NOT NULL,              -- Discord server ID
    inviter_id        BIGINT    NOT NULL,              -- member who sent the invitation
    -- Who the inviter said they were inviting. Only the inviter sees it.
    invitee_name      TEXT      NOT NULL CHECK (length(invitee_name) BETWEEN 1 AND 100),
    created_at        TIMESTAMP NOT NULL,
    expires_at        TIMESTAMP NOT NULL,              -- when Discord stops accepting the link
    status            TEXT      NOT NULL DEFAULT 'waiting'
                                CHECK (status IN ('waiting', 'joined', 'cancelled')),
    -- The member who joined with the link. NULL while waiting, and also when
    -- someone joined but the bot could not tell who (see docs/Architecture.md).
    joined_member_id  BIGINT,
    closed_at         TIMESTAMP,                       -- when it was joined or cancelled
    CHECK (expires_at > created_at),
    CHECK ((status = 'waiting') = (closed_at IS NULL)),
    CHECK (joined_member_id IS NULL OR status = 'joined'),
    CHECK (closed_at IS NULL OR closed_at >= created_at)
);

-- My invitations and the leaderboard read one member's, or every member's,
-- invitations in a server.
CREATE INDEX IF NOT EXISTS ix_invitations_inviter
    ON invitations (guild_id, inviter_id);

-- Every join checks the server's waiting invitations. The index covers only
-- those, so it stays small however many old invitations pile up.
CREATE INDEX IF NOT EXISTS ix_invitations_waiting
    ON invitations (guild_id, expires_at)
    WHERE status = 'waiting';

-- One row for each member the bot gave the Community Builder role, for
-- bringing more than 20 people into the server. The bot gives the role only
-- once: if an admin takes it away, it is not given back. A member the bot
-- could not give it to has no row, so the bot tries again later.
CREATE TABLE IF NOT EXISTS community_builders (
    guild_id   BIGINT    NOT NULL,                     -- Discord server ID
    member_id  BIGINT    NOT NULL,                     -- the member given the role
    given_at   TIMESTAMP NOT NULL,
    PRIMARY KEY (guild_id, member_id)
);
