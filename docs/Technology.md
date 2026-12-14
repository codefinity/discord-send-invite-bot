# Technologies

## Language
Python 3.14 (pinned in .python-version)

## Package and environment manager
uv

## Libraries
- discord.py: receives events from Discord and makes changes in Discord
- aiosqlite: async access to SQLite
- python-dotenv: loads the settings from the .env file

## Testing
pytest

## UI
Discord embeds, buttons, popups (modals) and select menus

## Database
SQLite. It can be replaced with Postgres later by adding a new driven adapter, without changing the core (see Architecture.md).

## Configuration
A .env file holding the bot token and the ID of the invite channel, and optionally the path of the database file. `.env.example` lists the settings.

## Deployment
Ubuntu 20.04.6 LTS server. Its system Python is 3.8, so Python 3.14 is installed through uv (`uv python install`), not apt.
