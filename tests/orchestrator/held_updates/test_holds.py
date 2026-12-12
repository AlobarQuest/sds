"""The pure match of a dependency update against a member's held updates (D-159): the name matched
exactly, the new version by SemVer precedence, build metadata ignored. A held version that can't be
read, for the same name, is couldn't check, never "not held"."""

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.orchestrator.held_updates import HeldUpdate, holds
from sds.propose.dependency import Dependency

NAME = "dep-qx47"


def held(new="1.2.0", dependency=NAME):
    return HeldUpdate(work="work-1", round=1, dependency=dependency, new=new)


def update(new, name=NAME):
    return Dependency(name=name, old="1.1.0", new=new)


@pytest.mark.parametrize("new", ["1.2.0", "1.2.0+build2"])
def test_the_same_precedence_is_held(new):
    assert holds((held(),), update(new)) is True


def test_a_held_version_with_build_metadata_holds_the_bare_one():
    assert holds((held("1.2.0+build1"),), update("1.2.0")) is True


@pytest.mark.parametrize("new", ["1.2.1", "1.2.0-rc.1", "1.3.0", "2.2.0"])
def test_another_precedence_isn_t_held(new):
    assert holds((held(),), update(new)) is False


@pytest.mark.parametrize("name", ["dep-qx4", "dep-qx47-extra", "DEP-QX47", " dep-qx47"])
def test_the_name_is_matched_exactly(name):
    assert holds((held(dependency=name),), update("1.2.0")) is False


def test_no_held_update_holds_nothing():
    assert holds((), update("1.2.0")) is False


def test_one_match_among_others_holds_it():
    others = (held("1.1.9"), held(dependency="dep-other"))
    assert holds((*others, held()), update("1.2.0")) is True


@pytest.mark.parametrize("new", ["1.2", "v1.2.0", "1.2.0.0", None])
def test_a_held_version_that_can_t_be_read_is_couldn_t_check(new):
    with pytest.raises(CouldntCheckError):
        holds((held(new),), update("1.2.0"))


def test_another_dependency_s_unreadable_version_isn_t_read():
    assert holds((held("1.2", dependency="dep-other"),), update("1.2.0")) is False
