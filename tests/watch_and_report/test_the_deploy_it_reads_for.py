"""Watch and report reads again only for an app Release deployed, which `deployed_in_round` says: a
running-commit call at Release recorded after Release's done line isn't a deploy, so there's no
read."""

from sds.modules.running_commit import call as running_commit
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Outcome
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import START
from tests.watch_and_report.conftest import DEPLOYS, INSTANCE, WORK, AtWatch, station

LATE_READ = Called(
    work=WORK,
    stage=Stage.RELEASE,
    round=1,
    by=INSTANCE,
    at=START,
    call=ModuleCall(name="the read", ask="made-up", module=running_commit.MODULE),
)


def test_a_read_after_releases_done_line_isnt_a_deploy_and_gives_no_read():
    at = AtWatch(part=DEPLOYS, extra=[LATE_READ])
    calls, returned = at.answer(station())
    assert calls != []
    assert all(call.module != running_commit.MODULE for call in calls)
    assert returned.outcome is Outcome.DONE
    assert "the app still reports" not in returned.line
