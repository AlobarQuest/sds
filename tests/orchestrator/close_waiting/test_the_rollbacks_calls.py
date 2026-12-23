"""D-152 and D-162: a call of the rollback's, other than the revert's own, still out at Watch and
report when the Warden closes the work isn't asked again: the close ends the work there, so nothing
more is deployed or moved. The close's account says SDS couldn't check what the call did, since it
may have been done, and the work runs to its line."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Lifted, Outcome
from sds.orchestrator.stages import Stage
from tests.orchestrator.close_waiting.conftest import past_the_limit
from tests.orchestrator.watch_and_report.conftest import Watching, deletes

OUT = {
    "deploy": ("deploys", "couldn't check whether the rollback's deploy started"),
    "put": ("puts", "couldn't check whether the default branch was moved to it"),
}


@pytest.mark.parametrize(("station", "said"), OUT.values(), ids=OUT.keys())
def test_a_call_out_when_the_work_is_closed_isnt_asked_again(close, station, said):
    watching = Watching(deployed=True).fails_and_goes_back()
    setattr(watching, station, [None])
    flow = watching.flow
    last = watching.run() if station == "deploys" else watching.rolls_back()
    assert last.kind is StepKind.WAITING
    stations = (watching.github, watching.landlord, watching.running, watching.healthy)
    kept = len(watching.calls())
    placed = [len(each.placed) for each in stations[1:]]
    flow.now = past_the_limit(watching)

    close(watching)

    [closed] = flow.of(Closed)
    assert said in (closed.account or "")
    if station == "puts":
        flow.record.add(
            Lifted(
                work=flow.work, stage=Stage.WATCH_AND_REPORT, round=1, by=flow.warden, at=flow.now
            )
        )
    assert watching.run().kind is StepKind.FINISHED
    assert [len(each.placed) for each in stations[1:]] == placed
    assert all(deletes(entry) for entry in watching.calls()[kept:])
    [line] = watching.lines()
    assert line.outcome is Outcome.DONE
