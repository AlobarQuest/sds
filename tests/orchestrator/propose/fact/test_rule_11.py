"""Rule 11 for work a fact starts, at Propose: the record names the module that reported the fact
as the proposal version's author, and the instance as the author of a stop."""

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Proposed, Stopped
from tests.orchestrator.propose.fact.conftest import MemberReader, reported


def test_rule_11_the_version_is_by_the_module_that_reported_the_fact(fact_flow):
    fact_flow.step()
    [proposed] = fact_flow.of(Proposed)
    assert proposed.by.kind is ActorKind.MODULE
    assert proposed.by == fact_flow.happened.by


def test_rule_11_a_stop_is_by_the_instance(fact_flow):
    fact_flow.members = MemberReader(reported(fact="another fact"))
    fact_flow.step()
    [stopped] = fact_flow.of(Stopped)
    assert stopped.by == fact_flow.instance
