"""Rule 10 at Verify: the stage gives only its outcome. After its done line, work that something
happened to start is accepted by SDS's check, and work a person at the client asked for waits for
their acceptance."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Accepted, AcceptedByCheck, Outcome
from sds.orchestrator.stages import Stage


def test_rule_10_sdss_check_accepts_work_that_something_happened_to_start(verifying):
    flow = verifying.to_the_check()
    assert verifying.outcome() is Outcome.DONE
    assert flow.run().kind is StepKind.FINISHED
    [accepted] = flow.of(AcceptedByCheck)
    assert (accepted.stage, accepted.round) == (Stage.RELEASE, 1)
    assert flow.of(Accepted) == []


def test_rule_10_work_the_client_asked_for_waits_for_their_acceptance(asked_for):
    flow = asked_for.to_the_check()
    assert asked_for.outcome() is Outcome.DONE
    assert flow.step().kind is StepKind.WAITING
    assert flow.of(AcceptedByCheck) == []
    assert flow.visits()[-1] == (Stage.VERIFY, 1)
    flow.accept()
    assert flow.run().kind is StepKind.FINISHED
