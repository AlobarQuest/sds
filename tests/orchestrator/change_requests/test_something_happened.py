"""Work that came in because something happened runs the same whether or not SDS takes change
requests. The runs of a restart, a backup, a rotation, and a security patch to their ends, in
`tests/members_and_directives/`, and of an update, in `tests/end_to_end/`, are in this release's own
state too, which refuses them."""

import pytest

from sds.intake.change_requests import ChangeRequests
from sds.orchestrator.entries import Outcome, Proposed, StageLine
from sds.orchestrator.stages import ORDER, Stage
from tests.orchestrator.propose.fact.conftest import FactFlow


def record_of(change_requests):
    flow = FactFlow()
    flow.change_requests = change_requests
    flow.run_to(Stage.RELEASE)
    return flow


@pytest.mark.parametrize("state", ChangeRequests)
def test_a_facts_work_runs_every_stage_on_to_release(state):
    flow = record_of(state)
    assert len(flow.of(Proposed)) == 1
    assert [(line.stage, line.outcome) for line in flow.of(StageLine)] == [
        (stage, Outcome.DONE) for stage in ORDER[: ORDER.index(Stage.RELEASE)]
    ]


def test_a_facts_works_record_is_the_same_in_both_states():
    refused, taken = (record_of(state) for state in (ChangeRequests.REFUSED, ChangeRequests.TAKEN))
    assert refused.record.kept == taken.record.kept
