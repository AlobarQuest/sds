"""Rule 35: under the Warden's stop, a client's request isn't refused either: nothing is added."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stop import Switch


def test_rule_35_under_the_wardens_stop_the_request_gets_no_line(asked):
    asked.step()
    before = list(asked.record.kept)
    asked.stop.script = lambda stage: Switch.STOPPED
    assert asked.step().kind is StepKind.HELD
    assert asked.record.kept == before
