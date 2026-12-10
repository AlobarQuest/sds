"""Nothing made in a round that isn't rebuilt goes on as before: in round 1, and in a round after a
failed Verify. Work someone asked for waits for the client's answer. Work something happened to
start goes to Release accepted by SDS's check, and Release refuses it, since Make made nothing."""

import pytest

from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import AcceptedByCheck, Outcome
from sds.orchestrator.kind_of_work import Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.release.stage import NOTHING_MADE, NotReleasableError, ReleaseStage
from tests.orchestrator.nothing_left.conftest import through_the_door

AFTER_A_FAILED_VERIFY = 2


def nothing_made_in(flow, door, round):
    """Make and Verify each need nothing in `round`; Verify fails in each round before it."""
    through_the_door(flow, door)

    def make(given):
        if given.round == round:
            return Returned(Outcome.NOTHING_NEEDED, "nothing was made")
        return Returned(Outcome.DONE, "made")

    def verify(given):
        if given.round == round:
            return Returned(Outcome.NOTHING_NEEDED, "nothing was made")
        return Returned(Outcome.FAILED, "a check failed")

    flow.stages[Stage.MAKE].script = make
    flow.stages[Stage.VERIFY].script = verify
    return flow


@pytest.mark.parametrize("round", [1, AFTER_A_FAILED_VERIFY])
def test_work_someone_asked_for_waits_for_the_clients_answer(flow, round):
    nothing_made_in(flow, Door.SOMEONE_ASKED, round)
    assert flow.run().kind is StepKind.WAITING
    assert flow.visits()[-1] == (Stage.VERIFY, round)


@pytest.mark.parametrize("round", [1, AFTER_A_FAILED_VERIFY])
def test_work_something_happened_to_start_goes_to_release_accepted_by_check(flow, round):
    nothing_made_in(flow, Door.SOMETHING_HAPPENED, round)
    flow.run_to(Stage.RELEASE)
    assert flow.visits()[-1] == (Stage.RELEASE, round)
    assert [entry.round for entry in flow.of(AcceptedByCheck)] == [round]


@pytest.mark.parametrize("round", [1, AFTER_A_FAILED_VERIFY])
def test_release_refuses_it_since_make_made_nothing(flow, round):
    nothing_made_in(flow, Door.SOMETHING_HAPPENED, round)
    flow.stages[Stage.RELEASE] = ReleaseStage()
    flow.run_to(Stage.RELEASE)
    with pytest.raises(StageRaisedError) as raised:
        flow.step()
    assert isinstance(raised.value.__cause__, NotReleasableError)
    assert NOTHING_MADE in str(raised.value.__cause__)
