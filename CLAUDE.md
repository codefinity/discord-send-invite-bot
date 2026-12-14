# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

This is a Discord bot that lets members send personal invite links and records who joined with them, and gives the Community Builder role to members with more than 20 joins, written in Python. It follows the architecture of the sibling project `discord-create-new-channel-bot`. All seven features in `docs/Features.md` are built and tested against fakes, but the bot has not yet been run against a live Discord server. The specification lives in `docs/`, and you should read it before you design anything:

- `docs/Features.md`: the behaviour the bot must have, and the open questions.
- `docs/Architecture.md`: the hexagonal design you must follow, and how the bot works out who joined.
- `docs/Technology.md`: the stack (Python, discord.py, aiosqlite, SQLite, python-dotenv, pytest).
- `docs/Documents.md`: the user docs required. They are written: `README.md` (at the root), `docs/Configure.md` (Discord setup, permissions, `.env`), `docs/Install.md` (run locally) and `docs/Deploy.md` (systemd service on Ubuntu 20.04.6). Keep them in step when behaviour, settings or permissions change. The invite link in Configure.md encodes the server-wide permissions as the integer 268520449 (84993, plus Manage Roles for the Community Builder role); Manage Channel is granted on the invite channel only.

## Commands

The project is managed with **uv**. Python 3.14 is pinned in `.python-version`, and `pyproject.toml` requires `>=3.14`.

```sh
uv sync                                     # create .venv and install dependencies
uv run main.py                              # run the bot (needs a .env file; see .env.example)
uv run pytest                               # run all tests
uv run pytest tests/test_record_join.py     # run one test file
uv run pytest -k "expired"                  # run tests whose names match
uv add <pkg>                                # add a runtime dependency
uv add --dev <pkg>                          # add a dev-only dependency
```

If a conda or other virtualenv is active, uv warns that `VIRTUAL_ENV` doesn't match `.venv` and ignores it; that is harmless. No linter or formatter is configured yet.

## Code layout

```
bot/core/domain/                  invitation.py (Invitation, InvitationStatus, lifetime, waiting limit, names),
                                  leaderboard.py (InviterCounts, rank_inviters), errors.py (DomainError types),
                                  community_builder.py (COMMUNITY_BUILDER_THRESHOLD, earns_community_builder)
bot/core/ports/driving/commands/  invitations.py (SendInvitation, CancelInvitation),
                                  housekeeping.py (RecordJoin, RecordDeletedLink, ReconcileInvitations)
bot/core/ports/driving/queries/   invitations.py (GetInviteAllowance, ListMyInvitations), leaderboard.py (GetLeaderboard)
bot/core/ports/driven/            InvitationRepository, InvitePlatform, MemberRoles (+ RoleRefused)
bot/core/use_cases/commands/      one folder per command, implementing its port
bot/core/use_cases/queries/       one folder per query, implementing its port
bot/core/use_cases/invite_rules.py  require_invite_channel / require_room_for_invitation (SendInvitation and GetInviteAllowance)
bot/core/use_cases/used_links.py    check_links / close_used_invitation (RecordJoin and ReconcileInvitations)
bot/core/use_cases/community_builders.py  award_community_builders (RecordJoin and ReconcileInvitations)
bot/adapters/driving/discord/     client.py (event handlers), use_cases.py (UseCases container given to the client),
                                  permissions.py (why the bot lacks a permission in the invite channel,
                                  role_problems: why it can't give the Community Builder role)
bot/adapters/driving/discord/ui/  panel.py (PanelView, Panel), send_invitation.py, my_invitations.py, leaderboard.py,
                                  joins.py, messages.py (replies; explain() maps every DomainError to text)
bot/adapters/driven/discord/      invite_platform.py (InvitePlatform), member_roles.py (MemberRoles)
bot/adapters/driven/sqlite/       invitation_repository.py (InvitationRepository), dbscript.sql
main.py                           composition root: reads .env, build_use_cases() wires everything, starts the client
tests/                            fakes.py (fake ports and FakeClock) + conftest.py; one test file per feature group;
                                  test_ui_text.py for the UI's text; the SQLite repository against a real file
```

All ports are async ABCs. A new use case is either a command or a query, and needs a driving port in `ports/driving/commands/` or `ports/driving/queries/`, an implementation in `use_cases/commands/<name>/` or `use_cases/queries/<name>/`, a field in `UseCases`, wiring in `main.build_use_cases`, and its `DomainError` types in `domain/errors.py` with a message in `ui/messages.explain`. Driving adapters import only driving ports, request types and read models, never use case classes; only `main.py` imports use case classes.

## Architecture

`docs/Architecture.md` has the full design. These are the rules that are easiest to break:

- **The core stays pure.** `bot/core/` must not import `discord`, `sqlite3` or `aiosqlite`. Test use cases with the fakes in `tests/fakes.py`.
- **Discord is on both sides.** Its event handlers and UI are the only driving adapter, and there is no REST API. The calls the bot makes to Discord about invite links go through the `InvitePlatform` port. Keep the event handlers and the `InvitePlatform` implementation in separate modules.
- **The database is behind a port.** `SqliteInvitationRepository` implements `InvitationRepository`, and it must be replaceable with a Postgres adapter without changes to the core.
- **Ports are async.** discord.py runs on asyncio, and a blocking database call would stall every other event.
- **Time comes from a clock.** Use cases take `clock` (default `utc_now`) so tests can set the time with `FakeClock`. Don't call `datetime.now()` in the core.
- **Light CQRS, by the reference project's design.** Commands change something and return at most what the reply needs (`SendInvitation` the link, `RecordJoin` the announcement's facts). Queries never change anything and return read models (frozen dataclasses defined in the query port), not domain entities. The UI asks a query for what to show instead of counting or ranking itself.
- **"Sent" has one meaning.** Every invitation that was not cancelled: `InvitationStatus.counts_as_sent` and `InviterCounts.sent`. `test_my_invitations_and_the_leaderboard_count_sent_invitations_alike` keeps them in step.
- **Only the inviter may cancel.** `CancelInvitation` checks it; the menu showing only the member's own invitations is not a check.
- **`main.py` is the composition root.** It is the only place that reads `.env` and chooses the adapters. The use cases need an `InvitePlatform` that needs the client, so `main.py` creates the client first and then sets `client.use_cases`. It also creates the `asyncio.Lock` that `RecordJoin` and `ReconcileInvitations` share.

## How joins are attributed (the subtle part)

Discord does not say which invite a new member used. The design in `docs/Architecture.md` ("Finding Who Joined") depends on all of these; changing one breaks the others:

- Links are created with **`max_uses=0`** (no limit). A link with a limit disappears when used up, and the bot could not tell that from a deleted link. Don't "fix" this to `max_uses=1`.
- The bot **deletes a link as soon as someone joins with it**, so a waiting invitation whose link has `uses > 0` is one somebody just joined with. Stateless: no in-memory use counts, so restarts lose nothing.
- `close_used_invitation` **records the join before deleting the link**. The other order loses the evidence, and a failed deletion would then lose the join too: `test_a_link_that_cannot_be_deleted_still_records_the_join` fails if the order is swapped.
- Joins are handled **one at a time** (the shared lock). Without it, a member joining while another's join is handled sees two used links and both lose their attribution; `test_a_member_who_joins_while_another_join_is_handled_is_still_counted` covers it.
- More than one used link at once means the bot can't tell who used which: each is recorded as joined with `joined_member_id = NULL`, never left waiting (that would make every later join ambiguous too).
- `mark_joined` / `mark_cancelled` only change a **waiting** invitation and return whether they did. That makes double claims and join/cancel races safe.
- `CancelInvitation` deletes the link **before** recording the cancellation, and tolerates `on_invite_delete` having recorded it first.
- `RecordDeletedLink` ignores expired links and the links the bot deletes itself after a join.

## Domain rules (from `docs/Features.md`)

- **One invite channel** (`INVITE_CHANNEL_ID`). `SendInvitation` and `GetInviteAllowance` refuse requests from any other channel with `NotInInviteChannel`. Links open the invite channel.
- **Lifetime** 7 days (`INVITATION_LIFETIME`, Discord's maximum for an expiring link). **Waiting limit** 10 per member (`MAX_WAITING_INVITATIONS`), counting only waiting, unexpired invitations. **Invitee name** 1-100 characters, whitespace collapsed (`clean_invitee_name`); only the inviter ever sees it, so it is left out of the public join announcement.
- **Expired is computed, never stored.** The database stores `waiting`, `joined` or `cancelled`; `Invitation.status_at(now)` returns `EXPIRED` for a waiting invitation past `expires_at`. `Invitation` refuses a stored `EXPIRED`.
- **Ranking** (`rank_inviters`): by joined, then sent, then member ID for a stable order; equal numbers share a rank (1, 2, 2, 4); members with nothing sent are left out.
- **Bots don't count**: `on_member_join` skips them.
- **Community Builder** (`domain/community_builder.py`): more than 20 joins (`COMMUNITY_BUILDER_THRESHOLD = 20`, so the 21st join earns it). Joins with an unknown member count. The role is given once and recorded in `community_builders`; an admin taking it away is final. `award_community_builders` gives the role, *then* records it, so a failure (member left, `RoleRefused`) leaves no row and is retried. It never raises, so a role problem never loses a join. `RecordJoin` awards only the join's inviter(s), including in the ambiguous branch; `ReconcileInvitations` awards everyone who earned it (backfill at start-up). `COMMUNITY_BUILDER_ROLE_ID` unset means the feature is off.
- **Open questions** are in `docs/Features.md` (members who leave or rejoin, a separate landing channel). Ask the user instead of guessing.

## discord.py details that matter here

- `on_member_join` needs the **Server Members Intent**, which is privileged: it must be turned on in the Developer Portal. `main.main` turns `PrivilegedIntentsRequired` into a clear message. `on_invite_delete` needs the `invites` intent (not privileged).
- Listing a channel's invites (`channel.invites()`) and deleting an invite both need **Manage Channels** on that channel; creating one needs **Create Instant Invite**. `on_ready` logs any permission the bot lacks in the invite channel, and what takes each away (`permission_problems` in `adapters/driving/discord/permissions.py`, which also holds `REQUIRED_PERMISSIONS`). The usual cause is a channel or category that denies a permission to @everyone: that applies to the bot too, despite its role's server-wide permissions, unless the bot's role is allowed it in the channel. Discord also takes Embed Links away whenever Send Messages is missing. A `Forbidden` during housekeeping is logged as one line pointing at that error, not a traceback.
- Giving a role needs **Manage Roles** (server-wide; channel overrides don't affect it) and the role must be **below the bot's highest role** and not managed by an integration. `role_problems` checks these in `on_ready`. `DiscordMemberRoles` turns `Forbidden` into `RoleRefused` and a missing member into `False`. The announcement mentions the role as `<@&id>` without pinging it (allowed mentions list users only); the panel mentions it in an embed, which never pings.
- Discord answers error code **30016** when a server has as many invites as it allows (1000); `DiscordInvitePlatform` turns it into `ServerInviteLimitReached`.
- The panel (`PanelView`, fixed custom IDs `invites:send`, `invites:mine`, `invites:leaderboard`) is a persistent view registered once in `setup_hook`. `_post` stops the copy it sends, so discord.py does not keep one view in memory per message. `Panel` recognises its old panels by the `invites:send` custom ID.
- `Panel.update` never raises, and coalesces: changes asked for while one is being made are made together afterwards (`to_bottom` wins over a redraw).
- A bot can DM only users who share a server with it and accept DMs from its members. So the bot **cannot DM the person invited**; it DMs the inviter a copy to forward instead (`send_dm_copy` in `ui/send_invitation.py`): a note, then the shareable invitation as a separate, plain-text message (no markdown, no `<t:>` timestamps, no invitee name), so forwarding or pasting it elsewhere carries only the invitation. A refused DM (`Forbidden`, code 50007) is expected and only logged at info level; the private reply then says so. Sending DMs needs no intent.
- The client is created with `allowed_mentions=AllowedMentions.none()`, so nothing pings unless a message says so; only `announce_join` pings (the new member and the inviter).
- On Python 3.14, `discord.utils.escape_markdown` triggers a `DeprecationWarning` from inside discord.py (`re.sub` with a positional `count`). It is harmless.
- Put `TextInput`s in a modal inside `discord.ui.Label`. A `TextInput`'s own `label` is deprecated since discord.py 2.6.

## Database schema

The schema is in `bot/adapters/driven/sqlite/dbscript.sql`, and `SqliteInvitationRepository.open` runs it on every start-up. It has two tables: `invitations`, keyed by the link's code, with one row per invitation, and `community_builders`, keyed by (guild_id, member_id), one row per member the bot gave the role (inserted with `ON CONFLICT DO NOTHING`). Rows are kept for good. Timestamps are UTC text in `CURRENT_TIMESTAMP`'s format (`'2026-12-14 18:30:00'`), written by the repository (`_to_db`), so they compare correctly as text; second precision. CHECK constraints keep the row consistent (`closed_at` set exactly when not waiting, `joined_member_id` only when joined). The script uses `IF NOT EXISTS` throughout, so running it again is harmless, but changing a table or index in it does not alter an existing database. It sticks to SQL that Postgres also accepts.

## Configuration and deployment

- Settings come from `.env` (ignored by git): `DISCORD_TOKEN`, `INVITE_CHANNEL_ID` (parsed by `main.parse_channel_id`), and optionally `COMMUNITY_BUILDER_ROLE_ID` (`main.parse_optional_role_id`; blank means no role is given) and `DATABASE_PATH` (default `bot.db`). `.env.example` documents them.
- The deployment target is **Ubuntu 20.04.6 LTS** (see `docs/Documents.md`). Ubuntu 20.04's system Python is 3.8, much older than the 3.14 this project requires, so the deployment instructions provision Python through uv (`uv python install`) and not through apt.
