# Architecture to be followed

## Hexagonal Architecture

The core holds the business logic and defines ports (interfaces) for everything it needs from outside. Adapters connect the core to the outside world:

```
Discord -> Driving adapters -> Core -> Driven adapters -> Discord, database
```

The core never imports `discord` or a database driver.

## Driving Adapters

All input comes from Discord, through discord.py. There is no REST API, because nothing outside Discord calls the bot. If something outside Discord ever needs to, add a new driving adapter for it; the core does not change.

Discord adapter (`adapters/driving/discord/`), which calls the core only through driving ports:
- Event handlers (`client.py`):
  - The bot connects (`on_ready`): it checks the invite channel and its own permissions there, and whether it can give the Community Builder role (`permissions.py`). Then it runs the reconcile use case, and shows the panel.
  - A member joins the server (`on_member_join`): records the join (which may give the inviter the Community Builder role), announces it, and moves the panel below the announcement.
  - An invite link is deleted (`on_invite_delete`): cancels its invitation if it was still waiting.
- UI: Discord embeds, buttons, popups (modals) and menus. The UI has its own folder, `adapters/driving/discord/ui/`, with one module per feature, kept apart from the event handlers. It is still part of this adapter: like the event handlers, it calls the core only through driving ports.
  - `panel.py`: the panel's persistent buttons, and `Panel`, which keeps one panel in the channel up to date.
  - `send_invitation.py`: the popup, the card with the member's new link, and the shareable copy DMed to the member (`send_dm_copy`). Sending the copy is how the result is shown, not a business rule, so it lives here and not in the core, like the join announcement.
  - `my_invitations.py`: the member's own list, and the menu to cancel one.
  - `leaderboard.py`: the leaderboard lines (shared with the panel), and the paged view.
  - `joins.py`: the join announcement, which says when the join earned the inviter the Community Builder role.
  - `messages.py`: replies, and `explain()`, which turns every `DomainError` into words.

Discord only lets a bot open a popup in reply to an interaction, such as a button click. That is why everything starts from the panel's buttons.

## Core

- `domain/`: the invitation entity and its rules (`invitation.py`: the 7-day lifetime, the limit of 10 waiting invitations, invitee names, status over time), how members are counted and ranked (`leaderboard.py`), who earns the Community Builder role (`community_builder.py`: more than 20 joins), and the `DomainError` types (`errors.py`).
- `ports/`: the interfaces that the core defines. Every method is async (`async def`), because discord.py runs on asyncio and a blocking call would stall every other event.
  - `driving/`: what the core offers to driving adapters. There is one port per use case, together with its request type, split into commands and queries (see Commands and Queries). The use cases implement these ports.
    - `commands/`: `invitations.py` (sending and cancelling) and `housekeeping.py` (recording joins and deleted links, and reconciling).
    - `queries/`: `invitations.py` (whether a member may send another, and their own invitations) and `leaderboard.py`.
  - `driven/`: what the core needs from outside. Driven adapters implement these ports.
    - `InvitationRepository`: saves and loads invitations, counts them by member, and records who was given the Community Builder role.
    - `InvitePlatform`: creates and deletes invite links in Discord, and reads how many times each has been used.
    - `MemberRoles`: gives a member a role in Discord. It raises `RoleRefused` when Discord won't, so the core can log one line instead of a traceback.
- `use_cases/`: one folder per use case, split like the driving ports.
  - `commands/`: `send_invitation`, `cancel_invitation`, `record_join`, `record_deleted_link` and `reconcile_invitations`.
  - `queries/`: `get_invite_allowance`, `list_my_invitations` and `get_leaderboard`.
  - `invite_rules.py`, `used_links.py` and `community_builders.py` hold rules that several use cases share: the invite channel and waiting-limit checks, finding the links that were used, and giving the Community Builder role (`award_community_builders`).

Use cases take the current time from a `clock` (default `utc_now`), so tests can set it.

## Commands and Queries

The core uses a light form of CQRS: use cases that change something (commands) are kept apart from use cases that only read (queries). There is no separate read database, no events and no command bus. The `UseCases` container given to the Discord client plays the part of a bus.

- Commands change Discord or the database. They return at most what the caller needs to reply: `SendInvitation` returns the new link, and `RecordJoin` who joined, whose invitation they used, how many have joined with that member's invitations, and whether that earned them the Community Builder role, for the announcement.
- Queries never change anything. They return read models (frozen dataclasses defined with their port, such as `MyInvitations` and `Leaderboard`), not domain entities.
  - `GetInviteAllowance` runs before the Send an invitation popup opens. It makes the same checks as `SendInvitation` (`invite_rules.py`), so the popup is never opened only for the invitation to be refused. The command checks again when it runs.
  - `ListMyInvitations` works out each invitation's status at the current time, including whether it has expired.
  - `GetLeaderboard` ranks the members (`rank_inviters`) and returns the part asked for, the server's totals, and the asking member's own place.
- The UI does not count or rank anything itself. It asks a query, so the rules live in the core and are tested there. "Sent" means the same everywhere: every invitation that was not cancelled (`InvitationStatus.counts_as_sent` and `InviterCounts.sent`, which a test keeps in step).
- Only the member who sent an invitation may cancel it. `CancelInvitation` checks this itself: each member's menu lists only their own invitations, but the UI is not a check.

## Driven Adapters

- Discord adapter (`adapters/driven/discord/`): implements `InvitePlatform` (`invite_platform.py`) and `MemberRoles` (`member_roles.py`) with discord.py. It is kept apart from the event handlers in `adapters/driving/discord/`, even though both use discord.py.
- SQLite adapter (`adapters/driven/sqlite/`): implements `InvitationRepository` with aiosqlite, and owns the schema (`dbscript.sql`). It must be replaceable with a Postgres adapter without any change to the core.

## Composition Root

`main.py` reads `.env`, builds the adapters, passes them to the use cases and starts the bot. It is the only file that knows whether SQLite or Postgres is in use. It also creates the lock that `RecordJoin` and `ReconcileInvitations` share.

## Data Ownership

Discord owns the invite links: whether each still exists, and how many times it has been used. The database stores what Discord does not know or forgets:
- who sent each invitation, and the name of the person they invited;
- when it was sent and when its link expires (Discord forgets a link once it expires or is deleted);
- what became of it: joined, by whom and when, or cancelled and when;
- which members the bot gave the Community Builder role, and when (table `community_builders`). Discord knows who has the role now, but not who the bot gave it to: without this record, the bot would give the role back to a member an admin took it from.

An expired invitation is stored as waiting: whether it has expired depends on the time, so the core works it out from `expires_at` (`Invitation.status_at`). Do not store link use counts: they belong to Discord, and a copy would go out of date as soon as someone joins.

## Finding Who Joined

Discord does not tell a bot which invite link a new member used. It does count how many times each link has been used. So:

- Each invitation's link has no limit on its uses. A link with a limit disappears when it is used up, and the bot could then not tell it was used rather than deleted.
- The bot deletes an invitation's link as soon as someone joins with it. A waiting invitation whose link has been used at all is therefore one that somebody has just joined with.
- When a member joins, `RecordJoin` compares the server's waiting invitations with their links' use counts (`check_links` in `used_links.py`). One used link: the join is recorded against its inviter, with the member. It records the join before it deletes the link (`close_used_invitation`), because once the link is gone the bot could no longer tell it was used.
- More than one used link means several members joined before the bot could handle the first. It cannot tell who used which, so each is recorded as joined by someone unknown (`joined_member_id` is NULL). Leaving them waiting would make every later join just as unclear.
- Joins are handled one at a time, with a lock that `RecordJoin` and `ReconcileInvitations` share. Without it, a member who joined while another's join was being handled would see both links used, and the bot could not tell which was theirs.
- `mark_joined` and `mark_cancelled` change only a waiting invitation, and say whether they did. So two handlers can never both claim one invitation, and a join and a cancellation that happen together leave it in one state.

## Keeping Discord and the Database in Step

The two can disagree. The bot may be offline when someone joins or when a link is deleted, or it may stop between creating a link and saving it.

- When sending an invitation: create the link in Discord, then save the invitation. If saving fails, delete the link. A link the bot does not know about would let people join uncounted.
- When cancelling: delete the link, then record the cancellation, so an invitation is never recorded as cancelled while its link still works. If the invitation stopped waiting in between, because `on_invite_delete` already recorded the cancellation, the cancel still succeeds. If someone joined with it just before, the member is told so.
- When someone deletes a link in Discord: `on_invite_delete` runs `RecordDeletedLink`, which cancels the invitation if it was waiting. It ignores links that expired, and the links the bot deletes itself after a join.
- Reconcile: when the bot connects, a waiting invitation whose link was used while the bot was offline counts as joined by someone unknown, and its link is deleted. One whose link no longer exists, though it has not expired, was deleted while the bot was offline, and is cancelled.
- The Community Builder role: give the role in Discord, then record that it was given. If giving it fails (the member left, or Discord refused), nothing is recorded, so the bot tries again: at the inviter's next join, and for every member who has earned it, each time the bot connects (reconcile). If recording fails, the member already has the role, and giving it again changes nothing. `RecordJoin` gives it only to the inviters of the join it handles; the reconcile gives it to everyone. Both run under the shared lock, so the role is never given twice at once. Failing to give it never loses the join: `award_community_builders` logs the failure and does not raise.
- Each event handler runs its use case through `_log_failure` or a `try`, so one failing step does not skip the rest.

## Folder Layout

```
bot/
  core/
    domain/         # invitation entity and rules, ranking, errors
    ports/
      driving/
        commands/   # invitations.py, housekeeping.py
        queries/    # invitations.py, leaderboard.py
      driven/       # InvitationRepository, InvitePlatform, MemberRoles
    use_cases/      # invite_rules.py, used_links.py and community_builders.py, shared by use cases
      commands/     # one folder per command
      queries/      # one folder per query
  adapters/
    driving/
      discord/      # event handlers, the UseCases the client is given, permission and role checks
        ui/         # panel.py, send_invitation.py, my_invitations.py, leaderboard.py, joins.py, messages.py
    driven/
      discord/      # InvitePlatform and MemberRoles implementations
      sqlite/       # InvitationRepository implementation, dbscript.sql
main.py             # composition root
```

## Database

SQLite. Postgres later, through a new driven adapter.
