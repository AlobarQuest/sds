"""Rule 11, for the work a reported fact starts: its first entry is by the module that reported."""

from dataclasses import replace

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Happened
from tests.orchestrator.happened.conftest import FIRST


def test_rule_11_only_a_module_starts_the_work_a_fact_starts():
    assert Happened.by_whom == {ActorKind.MODULE}


@pytest.mark.parametrize("kind", sorted(set(ActorKind) - {ActorKind.MODULE}, key=str))
def test_rule_11_no_one_else_does(kind):
    with pytest.raises(ValueError, match="can't be by"):
        replace(FIRST, by=Actor(kind, "someone"))


def test_rule_11_the_module_is_part_of_what_the_entry_is():
    assert replace(FIRST, by=Actor(ActorKind.MODULE, "module-2")) != FIRST
