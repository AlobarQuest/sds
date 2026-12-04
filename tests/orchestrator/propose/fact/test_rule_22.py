"""Rule 22 for work a fact starts, at Propose: no model writes its proposal version, and the kind
of fact's rule isn't run again, so nothing a model returns, nor a rule's answer now, decides its
kind."""

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Called, Proposed, Replied
from sds.orchestrator.stages import Stage


def test_rule_22_no_model_is_asked_and_no_call_is_placed(fact_flow):
    fact_flow.run_to(Stage.DECIDE)
    assert fact_flow.model.placed == []
    assert fact_flow.of(Called) == []
    assert fact_flow.of(Replied) == []


def test_rule_22_the_version_is_by_the_module_that_reported_the_fact(fact_flow):
    fact_flow.step()
    [proposed] = fact_flow.of(Proposed)
    assert proposed.by.kind is ActorKind.MODULE
    assert proposed.by == fact_flow.happened.by


def test_rule_22_the_kind_of_fact_s_rule_is_never_run(fact_flow):
    # The made-up kind's rule raises an assertion if it's run.
    fact_flow.run_to(Stage.DECIDE)
    assert len(fact_flow.of(Proposed)) == 1
