"""D-154 on the conveyor: for an app that passed its health read before the merge and fails it
after the set time, Watch and report places the rollback with the GitHub module, records its call
and reply, and then raises by name, adding no line and no move, so the work waits at Watch and
report past its limit as an alert. The rollback is neither a running-commit read nor a health read,
so it never waits and isn't dropped for ended work."""

from datetime import timedelta

import pytest

from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Moved, Replied
from sds.orchestrator.stages import Stage
from sds.watch_and_report.health_after import is_the_health_read
from sds.watch_and_report.read_again import is_a_read
from sds.watch_and_report.revert import REVERT, RevertWrittenError
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED, REVERT_COMMIT


def reverting():
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads = [COMMIT]
    watching.healths = [PASSED, FAILED]
    return watching


def test_a_failed_health_read_reaches_the_rollback_and_raises_the_written_error():
    watching = reverting()
    flow = watching.run_to_watch_and_report()
    for _ in range(4):
        assert flow.step().kind is StepKind.RAN
        assert flow.step().kind is StepKind.REPLIED
    kept = list(flow.record.kept)

    for _ in range(2):
        with pytest.raises(StageRaisedError) as raised:
            flow.step()
        assert type(raised.value.__cause__) is RevertWrittenError
        assert raised.value.__cause__.commit == REVERT_COMMIT

    [revert] = watching.reverts_asked()
    assert revert.call.name == REVERT
    assert any(
        isinstance(entry, Replied) and entry.call_name == REVERT for entry in flow.record.kept
    )
    assert flow.record.kept == kept
    assert watching.lines() == []
    assert flow.of(Moved)[-1].stage is Stage.WATCH_AND_REPORT
    limit = flow.limits.of(Stage.WATCH_AND_REPORT)
    past = flow.orchestrator.past_limit(
        flow.work, watching.arrival() + limit + timedelta(seconds=1)
    )
    assert past is not None
    assert past.stage is Stage.WATCH_AND_REPORT


def test_the_rollback_is_neither_a_read_nor_a_health_read():
    watching = reverting()
    with pytest.raises(StageRaisedError):
        watching.run()
    [revert] = watching.reverts_asked()

    assert isinstance(revert.call, ModuleCall)
    assert not is_a_read(revert.call)
    assert not is_the_health_read(revert.call)
