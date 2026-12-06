"""Rule 5: the flow runs one way. Work the client didn't accept never reaches Release as a
candidate, and starts no further round: to try again, the client sends a new request (D-132)."""

from sds.orchestrator.entries import Accepted, AcceptedByCheck, Moved, Stopped
from sds.orchestrator.stages import Stage
from tests.orchestrator.not_accepted.conftest import not_accepted


def test_rule_5_no_move_to_release_precedes_the_lines_move(flow):
    flow.run()
    not_accepted(flow)
    flow.run()
    assert flow.visits()[-2:] == [(Stage.VERIFY, 1), (Stage.WATCH_AND_REPORT, 1)]
    assert (Stage.RELEASE, 1) not in flow.visits()


def test_rule_5_no_further_round_starts(flow):
    flow.run()
    not_accepted(flow)
    flow.run()
    assert {round for _, round in flow.visits()} == {1}
    assert flow.of(Stopped) == []
    assert flow.of(Accepted) == []
    assert flow.of(AcceptedByCheck) == []


def test_rule_5_the_lines_come_before_the_move(flow):
    flow.run()
    not_accepted(flow)
    flow.step()
    kinds = [type(entry).__name__ for entry in flow.record.kept[-3:]]
    assert kinds == ["StageLine", "StageLine", Moved.__name__]
