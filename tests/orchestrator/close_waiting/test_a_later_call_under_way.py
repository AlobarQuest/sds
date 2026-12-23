"""Rule 6, for closed work with two calls out: the put, which isn't asked again, and then a branch's
delete, which a station answers off the loop. The work waits for the delete, and its reply is kept
at the first step once it's done, even under the Warden's stop, so the record says what it did."""

from sds.instance.off_the_loop import Background, StationOffTheLoop
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Lifted, Replied
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.orchestrator.close_waiting.conftest import past_the_limit
from tests.orchestrator.watch_and_report.conftest import Watching, deletes


def test_a_later_calls_reply_is_kept_under_the_stop_though_an_earlier_one_has_none(close):
    watching = Watching(deployed=True).fails_and_goes_back()
    watching.puts = [None]
    flow = watching.flow
    assert watching.rolls_back().kind is StepKind.WAITING
    flow.now = past_the_limit(watching)
    close(watching)
    flow.record.add(
        Lifted(work=flow.work, stage=Stage.WATCH_AND_REPORT, round=1, by=flow.warden, at=flow.now)
    )
    waiting = []
    flow.modules[GITHUB] = StationOffTheLoop(
        watching.github, Background(start=waiting.append, grace=0)
    )
    before = len(flow.of(Replied))

    while not waiting:
        assert flow.step().kind in (StepKind.RAN, StepKind.WAITING)
    delete = watching.calls()[-1]
    assert deletes(delete)
    step = flow.step()
    assert (step.kind, step.reason) == (
        StepKind.WAITING,
        f"{delete.call.name} is still under way",
    )
    flow.stop.script = lambda stage: Switch.STOPPED
    waiting.pop()()

    assert flow.step().kind is StepKind.HELD
    [kept] = flow.of(Replied)[before:]
    assert kept.call_name == delete.call.name
    assert waiting == []
