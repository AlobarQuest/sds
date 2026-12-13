"""Rule 11, for work stuck at Make (D-165): only an instance raises the work as stuck there, and only
the Warden retries it."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Retried
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.stuck_at_make.conftest import retried_entry, stuck_entry


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind is not ActorKind.INSTANCE])
def test_rule_11_every_actor_but_an_instance_is_refused_the_stuck_entry(flow, kind):
    with pytest.raises(ValueError, match="can't be by"):
        stuck_entry(flow, by=Actor(kind, "someone"))


def test_rule_11_the_stuck_entry_names_the_instance(flow, stuck):
    assert stuck().by == flow.instance


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind is not ActorKind.WARDEN])
def test_rule_11_every_actor_but_the_warden_is_refused_the_retry(flow, kind):
    with pytest.raises(ValueError, match="can't be by"):
        retried_entry(flow, by=Actor(kind, "someone"))


def test_rule_11_the_retry_of_stuck_work_names_the_warden(flow, stuck, retry):
    stuck()
    assert retry() == STORED
    assert [entry.by for entry in flow.of(Retried)] == [WHO_CLOSED]


def test_rule_11_the_retry_of_waiting_work_names_the_warden(flow, waiting, retry):
    waiting()
    assert retry() == STORED
    assert [entry.by for entry in flow.of(Retried)] == [WHO_CLOSED]
