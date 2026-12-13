"""Rule 28, for what Make made: SDS only adds to the record. A second `Made` for the round, even
with another candidate, never changes or replaces the one kept."""

from sds.make.candidate import Candidate
from sds.orchestrator.entries import Made
from sds.orchestrator.stages import Stage
from tests.orchestrator.made.conftest import CANDIDATE, calls_then_makes, made


def test_rule_28_another_candidate_for_the_round_leaves_the_kept_made_as_it_was(flow):
    calls_then_makes(flow)
    flow.run_to(Stage.MAKE)
    flow.step()
    flow.step()
    flow.step()
    [kept] = flow.of(Made)
    flow.stages[Stage.MAKE].script = lambda given: made(
        candidate=Candidate(commit="3" * 40, base="2" * 40)
    )
    flow.step()
    assert flow.of(Made) == [kept]
    assert kept.candidate == CANDIDATE
