"""D-154 on the conveyor: for an app that passed its health read before the merge and fails it
after the set time, Watch and report places the rollback with the GitHub module, then the revert's
head read, its deploy with the secret store module, and its running-commit read, recording each
call and reply. The app reporting the revert commit raises by name, adding no line and no move, so
the work waits at Watch and report past its limit as an alert. The rollback, the head read, and
the deploy are neither a running-commit read nor a health read, so they never wait and aren't
dropped for ended work; the revert's read is a running-commit read, which no longer waits."""

from datetime import timedelta

import pytest

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.modules.github import head_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Moved, Replied
from sds.orchestrator.stages import Stage
from sds.watch_and_report.health_after import is_the_health_read
from sds.watch_and_report.read_again import READ, is_a_read
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import (
    REVERT_DEPLOY,
    REVERT_HEAD,
    REVERT_READ,
    RevertLiveError,
)
from tests.orchestrator.watch_and_report.conftest import COMMIT, MEMBER, WAIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED, REVERT_COMMIT


def reverting(wait=0):
    watching = Watching(deployed=True, wait=wait).merges_after_a_health_read()
    watching.reads = [COMMIT, REVERT_COMMIT]
    watching.healths = [PASSED, FAILED]
    return watching


def test_a_failed_health_read_goes_through_the_revert_to_the_live_error():
    watching = reverting()
    flow = watching.run_to_watch_and_report()
    for _ in range(7):
        assert flow.step().kind is StepKind.RAN
        assert flow.step().kind is StepKind.REPLIED
    kept = list(flow.record.kept)

    for _ in range(2):
        with pytest.raises(StageRaisedError) as raised:
            flow.step()
        assert type(raised.value.__cause__) is RevertLiveError
        assert raised.value.__cause__.commit == REVERT_COMMIT

    names = [entry.call.name for entry in watching.calls()]
    assert names[-4:] == [REVERT, REVERT_HEAD, REVERT_DEPLOY, REVERT_READ]
    [deploy] = watching.asked_of(SECRET_STORE)
    assert isinstance(deploy.call, ModuleCall)
    assert deploy.call.ask == deploy_call.ask("app-a-web", REVERT_COMMIT)
    assert (deploy.call.may_act_on, deploy.call.may_delete) == ((MEMBER,), ())
    [head] = [entry for entry in watching.asked_of(GITHUB) if entry.call.name == REVERT_HEAD]
    assert head.call.ask == head_call.ask(REVERT_COMMIT)
    replied = {entry.call_name for entry in flow.record.kept if isinstance(entry, Replied)}
    assert {REVERT, REVERT_HEAD, REVERT_DEPLOY, REVERT_READ} <= replied
    assert flow.record.kept == kept
    assert watching.lines() == []
    assert flow.of(Moved)[-1].stage is Stage.WATCH_AND_REPORT
    limit = flow.limits.of(Stage.WATCH_AND_REPORT)
    past = flow.orchestrator.past_limit(
        flow.work, watching.arrival() + limit + timedelta(seconds=1)
    )
    assert past is not None
    assert past.stage is Stage.WATCH_AND_REPORT


def test_the_revert_read_doesnt_wait_again_after_the_merged_commits_read():
    watching = reverting(wait=WAIT)
    flow = watching.run_to_watch_and_report()
    flow.now = watching.arrival() + timedelta(seconds=WAIT)

    with pytest.raises(StageRaisedError) as raised:
        watching.run()

    assert type(raised.value.__cause__) is RevertLiveError
    assert [entry.call.name for entry in watching.reads_asked()] == [READ, REVERT_READ]


def test_the_rollback_the_head_read_and_the_deploy_are_neither_a_read_nor_a_health_read():
    watching = reverting()
    with pytest.raises(StageRaisedError):
        watching.run()
    acts = [
        *watching.reverts_asked(),
        *(entry for entry in watching.asked_of(GITHUB) if entry.call.name == REVERT_HEAD),
        *watching.asked_of(SECRET_STORE),
    ]

    assert len(acts) == 3
    for entry in acts:
        assert isinstance(entry.call, ModuleCall)
        assert not is_a_read(entry.call)
        assert not is_the_health_read(entry.call)
    [revert_read] = [e for e in watching.calls() if e.call.name == REVERT_READ]
    assert is_a_read(revert_read.call)
