# Deploy on Ubuntu 20.04.6 LTS

This guide runs the bot on an Ubuntu 20.04.6 LTS server as a systemd service. The service starts the bot when the server boots, and restarts it if it crashes.

## Before you start

You need:

- The bot set up in Discord, with its token and the invite channel's ID. See [Configure](Configure.md), steps 1 to 4.
- An Ubuntu 20.04.6 LTS server that you can reach over SSH with a user that can run `sudo`.
- Outgoing internet access on the server. The bot connects out to Discord, so you don't need to open any incoming ports.

Ubuntu 20.04 comes with Python 3.8, but the bot needs Python 3.14. You will install Python 3.14 with uv, only for the bot's user. Don't install Python with `apt`, and don't change the system's Python.

Run only one copy of the bot with the same token. If the bot is running on your computer, stop it before you start it on the server.

## 1. Install the tools

Install curl and git:

```sh
sudo apt update
sudo apt install -y curl git
```

Install uv into `/usr/local/bin`, so that every user can run it:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sudo env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
uv --version
```

## 2. Create a user for the bot

```sh
sudo adduser --system --group --home /opt/invitebot invitebot
```

The bot runs as the `invitebot` user, which can't log in. The user's home folder, `/opt/invitebot`, will hold the code, Python and the database.

## 3. Get the code

Open a shell as the bot's user. Run the rest of the commands in steps 3 to 6 in this shell:

```sh
sudo -u invitebot -H bash
cd ~
```

If the code is in a git repository that the server can reach, clone it:

```sh
git clone <repository-url> app
```

Otherwise, copy it from your computer:

1. On your computer, in the project folder, pack the code into an archive. Leave out your `.venv`, `.env` and database:

   ```sh
   tar --exclude=.git --exclude=.venv --exclude=.env --exclude="*.db" --exclude=__pycache__ --exclude=.pytest_cache -czf ../invitebot.tar.gz .
   scp ../invitebot.tar.gz <you>@<server>:/tmp/
   ```

   These commands work in PowerShell on Windows 10 and later, as well as on macOS and Linux.

2. On the server, in the bot user's shell, unpack the archive:

   ```sh
   mkdir app
   tar -xzf /tmp/invitebot.tar.gz -C app
   ```

## 4. Install Python and the libraries

```sh
cd ~/app
uv python install
uv sync --frozen --no-dev
```

- `uv python install` reads `.python-version` and installs Python 3.14 under `/opt/invitebot`. It warns that `/opt/invitebot/.local/bin` is not on your PATH. You can ignore the warning, because the bot runs the Python in `.venv` directly.
- `uv sync` creates `.venv` and installs the exact library versions from `uv.lock`, without the test tools.

## 5. Create the .env file

```sh
cp .env.example .env
chmod 600 .env
nano .env
```

Fill in `DISCORD_TOKEN`, `INVITE_CHANNEL_ID` and `COMMUNITY_BUILDER_ROLE_ID`, as described in [Configure](Configure.md#5-fill-in-the-env-file).

Also set `DATABASE_PATH=/opt/invitebot/bot.db`. This keeps the database outside the `app` folder, so it is safe when you replace the code.

## 6. Try the bot

```sh
.venv/bin/python main.py
```

When the bot logs `Sending invitations from '<name>' in '<server>'`, open the invite channel in Discord. The bot should have posted its panel there. Click **Send an invitation** to check that it works.

Press **Ctrl+C** to stop the bot, then type `exit` to leave the bot user's shell.

## 7. Run the bot as a service

Run this step as your own user, not in the bot user's shell: the bot's user can't use `sudo`. If you haven't left that shell yet, type `exit`. `whoami` should print your own username, not `invitebot`.

Create the service file:

```sh
sudo tee /etc/systemd/system/invitebot.service > /dev/null <<'EOF'
[Unit]
Description=Invite Discord bot
Wants=network-online.target
After=network-online.target

[Service]
User=invitebot
Group=invitebot
WorkingDirectory=/opt/invitebot/app
ExecStart=/opt/invitebot/app/.venv/bin/python main.py
Restart=on-failure
RestartSec=10
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=full
ProtectHome=yes

[Install]
WantedBy=multi-user.target
EOF
```

Start the service, and set it to start at boot:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now invitebot
systemctl status invitebot
```

The status should say `active (running)`.

## Everyday tasks

### Read the logs

```sh
journalctl -u invitebot -f          # follow new lines; Ctrl+C to stop
journalctl -u invitebot -b          # everything since the server booted
```

### Restart or stop the bot

Restart the bot after you change `.env`:

```sh
sudo systemctl restart invitebot
sudo systemctl stop invitebot
```

While the bot is stopped, nobody can send an invitation, and joins aren't announced. Links keep working, though, and more than one person can join with each. When the bot starts again, each invitation whose link was used counts as joined, but the bot can't tell who joined with it: see the [README](../README.md#limitations).

### Update the bot

Open a shell as the bot's user, and get the new code:

```sh
sudo -u invitebot -H bash
cd ~/app
git pull
```

If you copied the code instead, unpack the new archive over the old files with `tar -xzf /tmp/invitebot.tar.gz -C ~/app`.

Then, still in the bot user's shell, install any new libraries, leave the shell and restart the service:

```sh
uv sync --frozen --no-dev
exit
sudo systemctl restart invitebot
```

### Back up the database

`sqlite3` can copy the database safely while the bot is running:

```sh
sudo apt install -y sqlite3
sudo -u invitebot sqlite3 /opt/invitebot/bot.db ".backup '/opt/invitebot/bot-backup.db'"
```

Copy `bot-backup.db` somewhere off the server.

## Troubleshooting

| Problem | Cause and fix |
|---|---|
| `systemctl status` shows the service restarting again and again | The bot stops at start-up when a setting is wrong. Find the reason with `journalctl -u invitebot -n 50`, then see [Check the settings](Configure.md#6-check-the-settings). |
| The log says `Turn on the Server Members Intent` | Turn it on in the Developer Portal ([Configure](Configure.md), step 1.5), then restart the service. |
| `systemctl status` shows `status=200/CHDIR` | The service can't enter its `WorkingDirectory`, so the bot never starts. The code must be in `/opt/invitebot/app`, as in step 3: the service file's `ProtectHome=yes` hides `/home` from the service, so code under `/home` can't run. Move the code there, repeat step 4 as the bot's user, and use the service file from step 7 unchanged. |
| `systemctl status` shows `status=203/EXEC` | The service can't run `.venv/bin/python`. Usually `uv python install` and `uv sync` were run as another user, so `.venv` points to a Python that the bot's user can't reach. Delete `.venv` and repeat step 4 in the bot user's shell. |
| The log says `is not a text channel the bot can see` | `INVITE_CHANNEL_ID` is wrong, or the bot can't view that channel. |
| The log says `The bot is missing these permissions` | In the invite channel's settings > Permissions, allow the permissions it names to the bot's role ([Configure](Configure.md), step 3), then restart the bot. A permission denied to @everyone in the channel or its category is denied to the bot too, unless its role is allowed it there. |
| No panel appears in the invite channel | The bot can't post there. The log shows `Could not update the panel: the bot is missing a permission`. Allow Send Messages, Embed Links and Read Message History to the bot's role in the channel, then restart the bot. |
| Members are told `I'm missing a permission I need for that` | The bot lacks Create Invite or Manage Channel in the invite channel. |
| Members join with an invitation, but nothing is announced or counted | The bot lacks Manage Channel in the invite channel, so it can't see how often its links were used. The log shows `Could not record how ... joined`. |
| A member has had more than 20 people join with their invitations, but doesn't have the Community Builder role | When the bot starts, its log says whether it can give the role, and what to change if it can't (`The bot can't give the Community Builder role`). Fix it as in [Configure](Configure.md), step 4, and restart the bot: it then gives the role to everyone who has earned it. The bot never gives the role back to someone an admin took it from. A member who wasn't in the server when they earned it gets it the next time the bot starts. |
| A member gets no DM with their invitation | They don't accept DMs from the server's members. The bot's private reply tells them, and still holds the link. They can turn on **Direct Messages** in the server's **Privacy Settings**. |
| Two panels appear | Another copy of the bot is running with the same token, perhaps on your computer. Stop it. |
| `sudo` asks for the password for `invitebot` | You are still in the bot user's shell, and that user has no password and can't use `sudo`. Press Ctrl+C, type `exit`, and run the command again as your own user. |
| `uv: command not found` | uv isn't in `/usr/local/bin`. Repeat step 1. |
