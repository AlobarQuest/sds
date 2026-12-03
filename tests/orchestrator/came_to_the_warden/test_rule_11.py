"""Rule 11, for work that came to the Warden: the entry names who called the case, a model or a
module, and the conveyor's answer says so."""

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import CameToTheWarden, CaseForTheWarden
from tests.orchestrator.came_to_the_warden.conftest import came_to_the_warden


def test_rule_11_a_model_or_a_module_calls_the_case():
    assert CameToTheWarden.by_whom == {ActorKind.MODEL, ActorKind.MODULE}


@pytest.mark.parametrize("by", ["client", "warden", "instance"])
def test_rule_11_no_one_else_calls_it(flow, by):
    with pytest.raises(ValueError, match="can't be by"):
        came_to_the_warden(flow, by=getattr(flow, by))


@pytest.mark.parametrize("by", ["model_actor", "module_actor"])
@pytest.mark.parametrize("case", CaseForTheWarden)
def test_rule_11_the_entry_and_the_step_name_who_called_it(flow, came, by, case):
    actor = getattr(flow, by)
    entry = came(case, actor)
    assert entry.by == actor
    step = flow.step()
    assert step.kind is StepKind.CAME_TO_THE_WARDEN
    assert step.reason == f"the request is {case.value}, called by {actor.kind.value} {actor.name}"
