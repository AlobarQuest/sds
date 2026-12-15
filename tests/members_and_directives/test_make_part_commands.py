"""The footprint's Make part: the commands the member picks from those its toolchain module
declares (D-166)."""

from dataclasses import FrozenInstanceError

import pytest

from sds.members_and_directives.footprint import MakePart
from sds.modules.toolchain.npm_commands import allowed_commands


def test_a_make_part_picks_no_command_unless_given(member):
    assert MakePart(member, "app-a-repository").commands == ()


def test_a_make_part_keeps_its_picks_in_order(member):
    part = MakePart(member, "app-a-repository", commands=("lint", "test"))
    assert part.commands == ("lint", "test")
    assert allowed_commands(part.commands) == allowed_commands(("lint", "test"))


def test_a_make_part_takes_its_picks_by_name_only(member):
    with pytest.raises(TypeError):
        MakePart(*[member, "app-a-repository", ("test",)])


def test_a_make_parts_picks_cant_be_changed(member):
    part = MakePart(member, "app-a-repository", commands=("test",))
    with pytest.raises(FrozenInstanceError):
        setattr(part, "commands", ("test", "build"))


def test_make_parts_with_different_picks_differ(member):
    assert MakePart(member, "app-a-repository", commands=("test",)) != MakePart(
        member, "app-a-repository"
    )
