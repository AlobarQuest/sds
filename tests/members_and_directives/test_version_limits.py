"""A version limit: one member, one dependency, and a release version to stay below (D-138)."""

from dataclasses import FrozenInstanceError

import pytest

from sds.members_and_directives.version_limits import VersionLimit

# Distinctive, so a test can show a refusal repeats no value.
MARKED_NAME = "marked-dependency-zq"


def limit(member, dependency="left-pad", below="6.0.0"):
    return VersionLimit(member=member, dependency=dependency, below=below)


def test_a_release_version_is_taken(member):
    taken = limit(member)
    assert (taken.member, taken.dependency, taken.below) == (member, "left-pad", "6.0.0")


@pytest.mark.parametrize("wrong", ["app-a", None])
def test_a_version_limit_is_for_a_member(wrong):
    with pytest.raises(ValueError, match="a version limit is for a member"):
        limit(wrong)


@pytest.mark.parametrize("wrong", ["", "   ", None, 7, b"left-pad"])
def test_a_version_limit_names_its_dependency(member, wrong):
    with pytest.raises(ValueError, match="a version limit's dependency needs a name"):
        limit(member, dependency=wrong)


@pytest.mark.parametrize(
    "wrong", ["6", "6.0", "6.0.0-rc.1", "6.0.0+b1", "06.0.0", "v6.0.0", "6.0.0\n", "", None, 6]
)
def test_a_version_limit_is_a_release_version(member, wrong):
    with pytest.raises(ValueError, match="a version limit's version to stay below") as raised:
        limit(member, dependency=MARKED_NAME, below=wrong)
    assert MARKED_NAME not in str(raised.value)
    assert repr(wrong) not in str(raised.value)
    if isinstance(wrong, str) and wrong.strip():
        assert wrong.strip() not in str(raised.value)


def test_a_version_limit_cant_be_changed(member):
    with pytest.raises(FrozenInstanceError):
        setattr(limit(member), "below", "7.0.0")
