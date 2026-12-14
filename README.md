# Invite bot for Discord

This Discord bot lets members invite people to your server, and keeps a record of who invited whom. A member clicks a button in the invite channel, names the person they're inviting, and gets a personal invite link to send them. When that person joins, the bot records the join against the member, announces it, and updates the leaderboard.

## How it works

1. The bot keeps a **panel** in one text channel, the **invite channel**. The panel explains how inviting works, shows the top 10 inviters, and has three buttons.
2. A member clicks **Send an invitation**. A popup asks who they're inviting. The bot then shows them, and only them, a new invite link for that person. The link opens the invite channel, works for one person and expires after **7 days**.
3. The bot also DMs the member a ready-made invitation for that person: "You're invited to join <server> on Discord!", with who it's from, the link, and when it expires. The member forwards it in Discord, or copies it into a text message or any other app. (The bot can't DM the person being invited itself: Discord only lets bots message people who are in a server with them.)
4. When someone joins the server with the link, the bot records the join against the member and deletes the link, so nobody else can use it. It posts "🎉 @NewMember just joined, invited by @Member!" in the invite channel, and moves the panel below it.
5. The panel's leaderboard updates whenever an invitation is sent or cancelled, and whenever someone joins.
6. Once more than 20 people have joined with a member's invitations, the bot gives the member the **Community Builder** role, and says so in the announcement.

Everything is done with buttons, popups and menus: there are no commands to type.

## The buttons

| Button | What it does |
|---|---|
| Send an invitation | Asks who you're inviting, then gives you a personal invite link for them, and DMs you an invitation to forward to them. You can have up to 10 invitations waiting at once. |
| My invitations | Shows you, privately, every invitation you've sent: who it was for, whether they joined (and as whom), or whether it is still waiting or has expired. Waiting invitations show their link again, and a menu lets you cancel one, which makes its link stop working. |
| Leaderboard | Shows you, privately, every member who has sent an invitation, ranked by how many people joined with their invitations, then by how many they sent. Your own place is shown at the bottom. |

## Limitations

- Discord doesn't tell a bot which invite link a new member used. The bot works it out from how many times each of its links has been used. If two people join with two invitations at almost the same moment, the bot may not be able to tell who used which. Both invitations still count for their inviters, but the bot doesn't record who joined with them, and doesn't announce them.
- While the bot is offline, joins aren't announced, and an invitation's link keeps working after its first use. When the bot starts again, each invitation whose link was used counts as joined, without the name of who joined, and its link is deleted.
- The links open the invite channel, so new members should be able to view it.
- Members who turn off DMs from the server's members get no DM copy of their invitation. The bot tells them so, and the link is still in its private reply.
- Members who join with a link the bot didn't make, such as one an admin created, aren't counted for anyone.
- A member who joins and then leaves still counts for their inviter.
- If an admin deletes an invitation's link in Discord, the invitation is cancelled.
- The bot gives the Community Builder role only once. If an admin takes it away, the bot doesn't give it back. It never takes the role away itself.

## What the bot stores

The bot keeps a small SQLite database with one row for each invitation, and one for each member it gave the Community Builder role. Each row holds the server's ID, the inviter's user ID, the name the inviter typed for the person they invited, the link's code, when it was sent and when it expires, and what became of it: the user ID of the member who joined with it and when, or when it was cancelled. The Community Builder rows hold the server's ID, the member's user ID, and when the bot gave the role. Rows are kept for good. Only the inviter ever sees the name they typed. The bot does not store messages.

## Getting started

1. [Configure](docs/Configure.md): create the bot in Discord, invite it to your server, set up the invite channel and the Community Builder role, and fill in the `.env` file.
2. [Install](docs/Install.md): install the bot on your own computer and run it there.
3. [Deploy](docs/Deploy.md): run the bot as a service on an Ubuntu 20.04.6 LTS server.

## Development

The project uses [uv](https://docs.astral.sh/uv/) and Python 3.14.

```sh
uv sync          # install Python 3.14 if needed, and the dependencies
uv run pytest    # run the tests (they don't connect to Discord)
uv run main.py   # run the bot (needs a .env file)
```

These documents describe the design:

- [Features](docs/Features.md): what the bot does, and the questions still open.
- [Architecture](docs/Architecture.md): the hexagonal design that the code follows.
- [Technology](docs/Technology.md): the libraries and tools used.
