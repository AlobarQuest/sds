"""Rule 11, for what Make made: the record names the module whose reply `Made` rests on, never the
instance that records it."""

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Made
from sds.orchestrator.stages import Stage
from tests.orchestrator.made.conftest import calls_then_makes


def test_rule_11_made_names_the_module_that_replied(flow):
    other = Actor(ActorKind.MODULE, "the module that wrote the commit")
    flow.module.by = other
    calls_then_makes(flow)
    flow.run_to(Stage.VERIFY)
    assert [entry.by for entry in flow.of(Made)] == [other]
