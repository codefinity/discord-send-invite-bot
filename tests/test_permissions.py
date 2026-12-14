"""Explaining why the bot lacks a permission in the invite channel, or can't give the Community Builder role."""

import discord
import pytest

from bot.adapters.driving.discord.permissions import (
    REQUIRED_PERMISSIONS,
    permission_problems,
    role_problems,
)

ALL_NEEDED = discord.Permissions(**dict.fromkeys(REQUIRED_PERMISSIONS, True))
SERVER_WIDE = discord.Permissions(**{**dict.fromkeys(REQUIRED_PERMISSIONS, True), "manage_channels": False})


class FakeRole:
    def __init__(self, name: str, *, default: bool = False) -> None:
        self.name = name
        self._default = default

    def is_default(self) -> bool:
        return self._default


EVERYONE = FakeRole("@everyone", default=True)
BOT_ROLE = FakeRole("InviteBot")


class FakeMember:
    """The bot's own member: its roles, and what they have server-wide."""

    def __init__(self, guild_permissions: discord.Permissions = SERVER_WIDE) -> None:
        self.roles = [EVERYONE, BOT_ROLE]
        self.guild_permissions = guild_permissions


class FakeChannel:
    """A channel with permission overrides. have is what Discord works out the bot has there."""

    def __init__(self, have: discord.Permissions, overrides: dict | None = None) -> None:
        self.guild = type("Guild", (), {"default_role": EVERYONE})()
        self._have = have
        self._overrides = overrides or {}

    def permissions_for(self, member):
        return self._have

    def overwrites_for(self, target):
        return self._overrides.get(target, discord.PermissionOverwrite())


def without(*flags: str) -> discord.Permissions:
    return discord.Permissions(ALL_NEEDED.value & ~discord.Permissions(**dict.fromkeys(flags, True)).value)


def problems(channel, me=None):
    return dict(line.split(": ", 1) for line in permission_problems(channel, me or FakeMember()))


def test_no_problems_when_the_bot_has_everything():
    assert permission_problems(FakeChannel(ALL_NEEDED), FakeMember()) == []


def test_a_channel_that_denies_messages_to_everyone_denies_them_to_the_bot():
    # The case that is easiest to run into: a read-only channel. Embed Links
    # goes with Send Messages.
    channel = FakeChannel(
        without("send_messages", "embed_links"),
        {EVERYONE: discord.PermissionOverwrite(send_messages=False)},
    )
    found = problems(channel)
    assert list(found) == ["Send Messages", "Embed Links"]
    assert "denies it to @everyone" in found["Send Messages"]
    assert "while the bot can't send messages" in found["Embed Links"]


def test_manage_channel_must_be_allowed_in_the_channel():
    found = problems(FakeChannel(without("manage_channels")))
    assert found == {
        "Manage Channel": "the bot's roles don't have it, and the channel doesn't allow it to the bot's role"
    }


def test_names_a_role_whose_override_denies_it():
    channel = FakeChannel(
        without("create_instant_invite"), {BOT_ROLE: discord.PermissionOverwrite(create_instant_invite=False)}
    )
    assert "deny it to the bot's role 'InviteBot'" in problems(channel)["Create Invite"]


def test_names_an_override_for_the_bot_itself():
    me = FakeMember()
    channel = FakeChannel(without("read_message_history"), {me: discord.PermissionOverwrite(read_message_history=False)})
    assert "override for the bot itself" in problems(channel, me)["Read Message History"]


def test_a_channel_the_bot_cannot_view_takes_everything():
    found = problems(FakeChannel(discord.Permissions.none()))
    assert len(found) == len(REQUIRED_PERMISSIONS)
    assert all("can't view the channel" in why for name, why in found.items() if name != "View Channel")


@pytest.mark.parametrize("flag", list(REQUIRED_PERMISSIONS))
def test_every_permission_gets_a_reason(flag):
    [line] = permission_problems(FakeChannel(without(flag)), FakeMember(guild_permissions=without(flag)))
    assert line.startswith(REQUIRED_PERMISSIONS[flag] + ": ")


# --- Giving the Community Builder role ----------------------------------------


class RankedRole:
    """A role in the server's list: a higher position is higher in Server Settings > Roles."""

    def __init__(self, name: str, position: int, *, managed: bool = False) -> None:
        self.name = name
        self.position = position
        self.managed = managed

    def is_default(self) -> bool:
        return self.position == 0

    def __le__(self, other: "RankedRole") -> bool:
        return self.position <= other.position


class RoleGuild:
    owner_id = 1

    def __init__(self, *roles: RankedRole, self_role: RankedRole | None = None) -> None:
        self._roles = {role.position: role for role in roles}
        self.self_role = self_role

    def get_role(self, role_id: int):
        return self._roles.get(role_id)  # a role's ID is its position here


class BotMember:
    id = 2

    def __init__(self, top_role: RankedRole, *, manage_roles: bool = True) -> None:
        self.top_role = top_role
        self.guild_permissions = discord.Permissions(manage_roles=manage_roles)


BUILDER = RankedRole("Community Builder", 3)
ABOVE = RankedRole("InviteBot", 5)
BELOW = RankedRole("InviteBot", 2)


def test_no_role_problems_when_the_bot_can_give_it():
    assert role_problems(RoleGuild(BUILDER, ABOVE, self_role=ABOVE), BotMember(ABOVE), 3) == []


def test_a_role_id_that_is_not_a_role():
    [problem] = role_problems(RoleGuild(ABOVE), BotMember(ABOVE), 3)
    assert "no role with ID 3" in problem


def test_the_bot_needs_manage_roles_and_a_higher_role():
    found = role_problems(
        RoleGuild(BUILDER, BELOW, self_role=BELOW), BotMember(BELOW, manage_roles=False), 3
    )
    assert len(found) == 2
    assert "Manage Roles" in found[0]
    assert "drag 'InviteBot' above 'Community Builder'" in found[1]


def test_a_role_at_the_same_place_cannot_be_given():
    found = role_problems(RoleGuild(BUILDER, self_role=BUILDER), BotMember(BUILDER), 3)
    assert ["is not above" in problem for problem in found] == [True]


def test_a_role_that_belongs_to_an_integration_cannot_be_given():
    boost = RankedRole("Server Booster", 3, managed=True)
    [problem] = role_problems(RoleGuild(boost, ABOVE), BotMember(ABOVE), 3)
    assert "belongs to Discord or an integration" in problem
