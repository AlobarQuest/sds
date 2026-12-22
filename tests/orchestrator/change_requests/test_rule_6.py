"""Rule 6 for a client's request while SDS doesn't take change requests: Intake's line refuses it
and says why, every later stage gets one "nothing was needed" line, and the work finishes."""

from datetime import timedelta

from sds.intake.change_requests import WHY_REFUSED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Moved, Outcome, Requested, StageLine
from sds.orchestrator.kind_of_work import DOOR, WHY_INTAKE_ENDS_THE_WORK, Door
from sds.orchestrator.next_move import AFTER_INTAKE
from sds.orchestrator.stages import ORDER, Stage
from tests.orchestrator.change_requests.conftest import ASKED, RequestFlow


def test_rule_6_intakes_line_refuses_the_request_and_says_why(asked):
    asked.step()
    assert asked.step().kind is StepKind.RAN
    [line] = asked.of(StageLine)
    assert (line.stage, line.outcome, line.by) == (
        Stage.INTAKE,
        Outcome.NOTHING_NEEDED,
        asked.instance,
    )
    assert line.line == (
        "SDS refused this request, because SDS doesn't take change requests yet; nothing was "
        "changed"
    )
    assert DOOR.read(line.facts) is Door.SOMEONE_ASKED
    assert WHY_INTAKE_ENDS_THE_WORK.read(line.facts) is not None


def test_rule_6_every_later_stage_gets_one_line_and_the_work_finishes_with_no_alert(asked):
    steps = [asked.step() for _ in range(5)]
    assert steps[-1].kind is StepKind.FINISHED
    assert not any(step.alert for step in steps)
    lines = asked.of(StageLine)
    assert [line.stage for line in lines] == list(ORDER)
    assert all(line.outcome is Outcome.NOTHING_NEEDED for line in lines)
    for line in lines[1:-1]:
        assert line.line == f"nothing was needed, because {WHY_REFUSED}"
    assert AFTER_INTAKE == ORDER[1:-1]


def test_rule_6_the_record_holds_the_request_as_typed_and_only_lines_and_moves(asked):
    asked.run()
    [request] = asked.of(Requested)
    assert request.text == ASKED
    assert {type(entry) for entry in asked.record.kept} == {Requested, Moved, StageLine}
    for station in (asked.model, asked.module, asked.person):
        assert station.placed == []


def test_rule_6_the_whole_run_from_each_point_ends_the_same(asked):
    assert asked.run().kind is StepKind.FINISHED
    whole = list(asked.record.kept)
    for length in range(1, len(whole)):
        again = RequestFlow()
        again.record.kept = whole[:length]
        again.now = again.start + timedelta(minutes=length)
        assert again.run().kind is StepKind.FINISHED
        assert again.record.kept == whole
