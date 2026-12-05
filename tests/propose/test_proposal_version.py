"""A proposal version holds exactly its parts, and nothing else."""

from dataclasses import FrozenInstanceError, fields

import pytest

from sds.propose.proposal_version import PARTS, ProposalVersion
from sds.record.samples import VERSION


def test_it_holds_exactly_its_parts():
    assert tuple(field.name for field in fields(ProposalVersion)) == PARTS
    assert tuple(VERSION.content()) == PARTS


def test_it_cant_be_changed():
    with pytest.raises(FrozenInstanceError):
        setattr(VERSION, "restatement", "another")


def test_a_break_and_a_follow_up_are_optional():
    version = ProposalVersion(
        restatement="r",
        what_would_change="w",
        may_touch=VERSION.may_touch,
        client="c",
        member="m",
        what_the_client_sees="s",
    )
    assert (version.breaks_asked_for, version.follow_ups) == ((), ())


def test_it_holds_no_kind_unless_its_given_one():
    assert VERSION.kind is None
    assert VERSION.content()["kind"] is None


def test_it_holds_no_dependency_unless_its_given_one():
    assert VERSION.dependency is None
    assert VERSION.content()["dependency"] is None
