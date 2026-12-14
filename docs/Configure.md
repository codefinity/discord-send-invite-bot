# Configure

This guide covers everything the bot needs before it can run. You create the bot in Discord, invite it to your server, set up the invite channel and the Community Builder role, and fill in the `.env` file. Then follow [Install](Install.md) to run the bot on your computer, or [Deploy](Deploy.md) to run it on a server.

## 1. Create the bot in Discord

1. Open the [Discord Developer Portal](https://discord.com/developers/applications) and sign in.
2. Click **New Application** and give it a name. Members will see this name on the bot. Click **Create**.
3. On the **General Information** page, copy the **Application ID**. You need it for the invite link in step 2.
4. On the **Bot** page, click **Reset Token** and copy the token. This is your `DISCORD_TOKEN`.
   - Discord shows the token only once. If you lose it, reset it again. The old token then stops working.
   - Anyone who has the token can control the bot, so keep it private. Never commit it to git; the project's `.gitignore` already excludes `.env`.
5. On the same page, under **Privileged Gateway Intents**, turn on **Server Members Intent** and click **Save Changes**. The bot needs it to see members join the server. Leave the other two intents off.

## 2. Invite the bot to your server

You need the **Manage Server** permission on the server.

Open this link, with your Application ID in place of `APPLICATION_ID`:

```
https://discord.com/oauth2/authorize?client_id=APPLICATION_ID&scope=bot&permissions=268520449
```

Choose your server, leave every permission ticked, and click **Authorize**.

The number at the end of the link grants exactly these permissions. If you build the link yourself under **OAuth2 > URL Generator**, tick the `bot` scope and these permissions:

| Permission | What the bot uses it for |
|---|---|
| View Channels | Seeing the invite channel |
| Send Messages | Posting the panel and the join announcements |
| Embed Links | Formatting the panel, the leaderboard and members' invitations as embeds |
| Read Message History | Finding the panel it posted before it restarted |
| Create Invite | Creating each invitation's link |
| Manage Roles | Giving members the Community Builder role (step 4) |

The bot needs one more permission, **Manage Channel**, but only in the invite channel. Step 3 grants it there, instead of in every channel of the server.

Discord creates a role named after the bot that holds these permissions. Don't remove the permissions from that role. The bot doesn't need **Administrator**, so don't give it that.

## 3. Prepare the invite channel

Members send invitations from one text channel, the **invite channel**: for example "#invite-friends". The links the bot makes open that channel, so new members arrive there and see who invited them.

1. Create a text channel for invitations, or choose one.
2. Everyone who should be able to invite needs **View Channel** in it. New members need it too, to see where they arrived. Members don't need Send Messages: they only click buttons. You can deny Send Messages to @everyone, to keep the channel to the panel and the join announcements.
3. Open the channel's settings > **Permissions**, add the bot's role, and allow all of these: **View Channel**, **Send Messages**, **Embed Links**, **Read Message History**, **Create Invite** and **Manage Channel**.
   - Manage Channel is needed only here: the bot uses it to see how many times its links have been used, and to delete them.
   - The others are needed because a permission denied to @everyone in a channel, or in its category, is denied to the bot too, even though its role has it for the whole server. Allowing them to the bot's role in the channel overrides that. Without it, a channel where @everyone can't send messages is one where the bot can't post its panel either.
4. In Discord, open **User Settings > Advanced** and turn on **Developer Mode**. Then right-click the channel and choose **Copy Channel ID**. This is your `INVITE_CHANNEL_ID`.

## 4. Set up the Community Builder role

The bot gives the **Community Builder** role to a member once more than 20 people have joined with their invitations. It gives the role once and remembers that it did: if you take the role away from someone, the bot doesn't give it back. To go without the role, skip this step and leave `COMMUNITY_BUILDER_ROLE_ID` empty.

1. Open **Server Settings > Roles**, click **Create Role**, name it "Community Builder" and save. You can choose another name: the bot finds the role by its ID. The bot gives the role without asking anyone, so don't give it a permission you wouldn't give every such member.
2. In the list of roles, drag the bot's role (it has the bot's name) **above** Community Builder. Discord lets a member, bots included, give only the roles below their own highest role.
3. Click the bot's role and check that **Manage Roles** is on under **Permissions**. The invite link in step 2 turns it on. If you invited the bot with an older link, turn it on here. Channel permissions don't affect it.
4. Right-click Community Builder in the list and choose **Copy Role ID**. (This needs Developer Mode, from step 3.4.) This is your `COMMUNITY_BUILDER_ROLE_ID`.

Manage Roles lets the bot give and take any role below its own. The bot only ever gives the Community Builder role.

If members already earned the role before you set it up, the bot gives it to them the next time it starts.

## 5. Fill in the .env file

The bot reads its settings from a file named `.env` in the folder it is started from. In the bot's folder, copy `.env.example` to `.env` and fill in the values:

| Setting | Required | What it is |
|---|---|---|
| `DISCORD_TOKEN` | Yes | The token from step 1. |
| `INVITE_CHANNEL_ID` | Yes | The invite channel's ID from step 3. |
| `COMMUNITY_BUILDER_ROLE_ID` | No | The Community Builder role's ID from step 4. Leave it empty and nobody is given the role. |
| `DATABASE_PATH` | No | Where the bot keeps its SQLite database file. The default is `bot.db` in the folder the bot is started from. The bot creates the file, but the folder must already exist. |

For example:

```sh
DISCORD_TOKEN=your-bot-token
INVITE_CHANNEL_ID=123456789012345678
COMMUNITY_BUILDER_ROLE_ID=234567890123456789
DATABASE_PATH=/opt/invitebot/bot.db
```

- Keep `.env` private, because it holds the token. On Linux, run `chmod 600 .env`.
- If a setting is also set as an environment variable, the environment variable wins over `.env`.
- Restart the bot after you change `.env`.
- If you change `INVITE_CHANNEL_ID` later, invitations already sent keep links to the old channel. The bot can no longer see those links, so when it restarts it cancels the invitations, and anyone who joins with one isn't counted. Delete the old links under Server Settings > Invites.

## 6. Check the settings

When the bot starts, it checks the settings and stops if one is wrong:

| Message | What to do |
|---|---|
| `DISCORD_TOKEN is not set. Add the bot's token to the .env file.` | Add the token. Check that the file is named `.env` and is in the folder you start the bot from. |
| `INVITE_CHANNEL_ID must be the numeric ID of the text channel for invitations.` | Paste the channel ID only: digits, with no quotes or `#`. |
| `COMMUNITY_BUILDER_ROLE_ID must be the numeric ID of the Community Builder role, or left empty.` | Paste the role ID only: digits, with no quotes, `@` or role name. |
| `Turn on the Server Members Intent in the Discord Developer Portal ...` | Do step 1.5, then start the bot again. |
| `Improper token has been passed.` | The token is wrong, or it was reset. Copy a new one from the **Bot** page. |

Once the bot is connected, it logs one of these:

- `Sending invitations from '<name>' in '<server>'`: the invite channel is set up. The bot then posts its panel there.
- `Channel <ID> in INVITE_CHANNEL_ID is not a text channel the bot can see`: the ID is for a channel that is not a text channel, or that is in a server the bot isn't in, or that the bot can't view.

It also logs `The bot is missing these permissions in '<name>': ...` if it lacks any permission it needs in the invite channel. Allow them to the bot's role in the channel's permissions, as in step 3, and restart the bot.

For the Community Builder role, it logs one of these:

- `Giving 'Community Builder' to members once more than 20 people joined with their invitations`: the role is set up.
- `COMMUNITY_BUILDER_ROLE_ID is not set, so nobody is given the Community Builder role`: leave it like that if you don't want the role, or do step 4.
- `The bot can't give the Community Builder role: ...`, followed by what to change: the ID is not a role in the server, the bot's role lacks Manage Roles, or the bot's role is not above Community Builder. Fix it as in step 4 and restart the bot. It then gives the role to everyone who has earned it.

## Fixed settings

These are set in code, in `bot/core/domain/invitation.py` and `bot/core/domain/community_builder.py`, not in `.env`:

| Setting | Value | What it is |
|---|---|---|
| `INVITATION_LIFETIME` | 7 days | How long a link works. Discord allows at most 7 days for a link that expires. |
| `MAX_WAITING_INVITATIONS` | 10 | How many invitations a member can have waiting at once. |
| `INVITEE_NAME_MAX_LENGTH` | 100 | The longest name a member can type for the person they invite. The database also checks it, in `dbscript.sql`. |
| `COMMUNITY_BUILDER_THRESHOLD` | 20 | A member gets the Community Builder role once more than this many people have joined with their invitations: with the 21st. |

The panel shows the top 10 inviters (`PANEL_TOP` in `bot/adapters/driving/discord/ui/panel.py`), and My invitations lists the 15 most recent (`SHOWN` in `ui/my_invitations.py`).
