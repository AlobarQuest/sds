"""The footprint's Make part: the landlord's name for the member's repository."""

from dataclasses import FrozenInstanceError

import pytest

from sds.members_and_directives.footprint import MakePart


def test_a_make_part_keeps_its_member_and_the_landlords_name_for_its_repository(member):
    part = MakePart(member, "app-a-repository")
    assert (part.member, part.repository) == (member, "app-a-repository")


def test_a_make_part_takes_its_fields_by_name(member):
    assert MakePart(member=member, repository="app-a-repository") == MakePart(
        member, "app-a-repository"
    )


def test_a_make_part_cant_be_built_without_its_repository(member):
    with pytest.raises(TypeError):
        MakePart(**{"member": member})


def test_a_make_part_cant_be_changed(member):
    with pytest.raises(FrozenInstanceError):
        setattr(MakePart(member, "app-a-repository"), "repository", "app-b-repository")


def test_a_longest_landlord_name_is_taken(member):
    assert MakePart(member, "a" * 63).repository == "a" * 63
