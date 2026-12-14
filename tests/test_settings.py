"""Reading the invite channel ID and the Community Builder role ID from .env."""

import pytest

from main import parse_channel_id, parse_optional_role_id


@pytest.mark.parametrize(("raw", "expected"), [("123", 123), (" 123 ", 123), ("1234567890123456789", 1234567890123456789)])
def test_parses_a_channel_id(raw, expected):
    assert parse_channel_id(raw) == expected


@pytest.mark.parametrize("raw", ["", "  ", "abc", "123,456", "-5", "12.5", '"123"', "<#123>"])
def test_refuses_anything_but_one_channel_id(raw):
    with pytest.raises(ValueError):
        parse_channel_id(raw)


@pytest.mark.parametrize(("raw", "expected"), [("", None), ("  ", None), ("123", 123), (" 1234567890123456789 ", 1234567890123456789)])
def test_the_community_builder_role_id_is_optional(raw, expected):
    assert parse_optional_role_id(raw) == expected


@pytest.mark.parametrize("raw", ["abc", "Community Builder", "<@&123>", "-5"])
def test_refuses_anything_but_one_role_id(raw):
    with pytest.raises(ValueError):
        parse_optional_role_id(raw)
