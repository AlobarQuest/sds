"""Rule 11, for stuck work: only an instance raises the work as stuck."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Stuck
from tests.orchestrator.stuck.conftest import stuck_entry


def test_rule_11_only_an_instance_raises_the_work_as_stuck():
    assert Stuck.by_whom == {ActorKind.INSTANCE}


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind is not ActorKind.INSTANCE])
def test_rule_11_every_other_actor_is_refused(flow, kind):
    with pytest.raises(ValueError, match="can't be by"):
        stuck_entry(flow, by=Actor(kind, "someone"))


def test_rule_11_the_entry_names_the_instance(flow, stuck):
    assert stuck().by == flow.instance
