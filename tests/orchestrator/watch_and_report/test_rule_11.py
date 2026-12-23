"""Rule 11, for held work: the `Held` entry names the instance, and refuses any other actor."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Held
from sds.orchestrator.stages import Stage
from tests.orchestrator.watch_and_report.conftest import Watching
from tests.watch_and_report.conftest import BASE


def test_rule_11_only_an_instance_holds_the_work():
    assert Held.by_whom == {ActorKind.INSTANCE}


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind is not ActorKind.INSTANCE])
def test_rule_11_every_other_actor_is_refused(kind):
    with pytest.raises(ValueError, match="can't be by"):
        Held(
            work="work-1",
            stage=Stage.WATCH_AND_REPORT,
            round=1,
            by=Actor(kind, "someone"),
            at=Watching().flow.now,
            commit=BASE,
        )


def test_rule_11_the_held_entry_on_the_conveyor_names_the_instance():
    watching = Watching(deployed=True).fails_and_goes_back()

    assert watching.run().kind is StepKind.CHANGE_HELD

    [held] = watching.flow.of(Held)
    assert held.by == watching.flow.orchestrator.instance
