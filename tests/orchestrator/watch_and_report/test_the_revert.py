"""D-154 on the conveyor: for an app that passed its health read before the merge and fails it
after the set time, Watch and report places the rollback with the GitHub module, then the revert's
head read, its deploy with the secret store module, and its running-commit read, recording each
call and reply. The app reporting the revert commit gives back held: the step adds the `Held`
entry, by the instance, and no line and no move, so the work waits held at Watch and report as an
alert. The rollback, the head read, and the deploy are neither a running-commit read nor a health
read, so they never wait and aren't dropped for ended work; the revert's read is a running-commit
read, which no longer waits.

Closing and cancelling held work are as they were before the hold: the Warden's close is refused
until the work is past Watch and report's limit, and then kept, with Watch and report's account
naming the revert commit the app runs, and the work stays held with no line. The client's cancel is
refused, since Release started."""

import secrets
from datetime import timedelta

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import Refusal, Taken
from sds.modules.github import head_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.cancel_my_work import CancelArrival, cancel_my_work
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.closing import CantClose
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed, Held, Moved, Replied
from sds.orchestrator.stage_account import READ as ACCOUNT_READ
from sds.orchestrator.stages import Stage
from sds.watch_and_report.health_after import is_the_health_read
from sds.watch_and_report.read_again import READ, is_a_read
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD, REVERT_READ
from tests.orchestrator.cancel.conftest import KnowsOneToken as ClientsChecker
from tests.orchestrator.close.conftest import KnowsOneToken as WardensChecker
from tests.orchestrator.watch_and_report.conftest import COMMIT, MEMBER, WAIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED, REVERT_COMMIT

SECOND = timedelta(seconds=1)


def reverting(wait=0):
    watching = Watching(deployed=True, wait=wait).merges_after_a_health_read()
    watching.reads = [COMMIT, REVERT_COMMIT]
    watching.healths = [PASSED, FAILED]
    return watching


def held_work():
    """Work held at Watch and report."""
    watching = reverting()
    watching.run_to_watch_and_report()
    assert watching.run().kind is StepKind.CHANGE_HELD
    return watching


def test_a_failed_health_read_goes_through_the_revert_to_the_hold():
    watching = reverting()
    flow = watching.run_to_watch_and_report()
    for _ in range(7):
        assert flow.step().kind is StepKind.RAN
        assert flow.step().kind is StepKind.REPLIED

    first = flow.step()
    kept = list(flow.record.kept)
    again = flow.step()

    [hold] = flow.of(Held)
    assert (hold.stage, hold.round, hold.by, hold.commit) == (
        Stage.WATCH_AND_REPORT,
        1,
        flow.orchestrator.instance,
        REVERT_COMMIT,
    )
    assert first == again
    assert (first.kind, first.reason, first.alert) == (StepKind.CHANGE_HELD, hold.said, True)
    assert flow.record.kept == kept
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
    assert watching.lines() == []
    assert flow.of(Moved)[-1].stage is Stage.WATCH_AND_REPORT
    limit = flow.limits.of(Stage.WATCH_AND_REPORT)
    past = flow.orchestrator.past_limit(flow.work, watching.arrival() + limit + SECOND)
    assert past is not None
    assert past.stage is Stage.WATCH_AND_REPORT


def test_the_revert_read_doesnt_wait_again_after_the_merged_commits_read():
    watching = reverting(wait=WAIT)
    flow = watching.run_to_watch_and_report()
    flow.now = watching.arrival() + timedelta(seconds=WAIT)

    assert watching.run().kind is StepKind.CHANGE_HELD

    assert [entry.call.name for entry in watching.reads_asked()] == [READ, REVERT_READ]


def test_the_rollback_the_head_read_and_the_deploy_are_neither_a_read_nor_a_health_read():
    watching = reverting()
    assert watching.run().kind is StepKind.CHANGE_HELD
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


def test_the_wardens_close_of_held_work_is_kept_past_the_limit_and_the_work_stays_held():
    watching = held_work()
    flow = watching.flow
    token = SecretValue(f"made-up-{secrets.token_hex(16)}")
    checker = WardensChecker(token)
    past = watching.arrival() + flow.limits.of(Stage.WATCH_AND_REPORT) + SECOND

    early = close_the_work(
        flow.record, checker, CloseArrival(flow.work, token, flow.now), limits=flow.limits
    )
    answer = close_the_work(
        flow.record, checker, CloseArrival(flow.work, token, past), limits=flow.limits
    )
    flow.now = past
    steps = [flow.step() for _ in range(3)]

    assert early.taken is Taken.REFUSED
    assert early.reason == f"{Refusal.CANT_CLOSE.value}: {CantClose.DIDNT_COME_TO_THE_WARDEN.value}"
    assert answer.taken is Taken.STORED
    [closed] = flow.of(Closed)
    assert (closed.stage, closed.account) == (
        Stage.WATCH_AND_REPORT,
        ACCOUNT_READ.format(commit=REVERT_COMMIT),
    )
    [hold] = flow.of(Held)
    assert all((step.kind, step.reason) == (StepKind.CHANGE_HELD, hold.said) for step in steps)
    assert watching.lines() == []


def test_the_clients_cancel_of_held_work_is_refused_and_adds_nothing():
    watching = held_work()
    flow = watching.flow
    token = SecretValue(f"made-up-{secrets.token_hex(16)}")
    kept = list(flow.record.kept)

    answer = cancel_my_work(
        flow.record, ClientsChecker(token), CancelArrival(work=flow.work, token=token, at=flow.now)
    )

    assert answer.taken is Taken.REFUSED
    assert answer.reason == f"{Refusal.CANT_CANCEL.value}: {CantCancel.RELEASE_STARTED.value}"
    assert flow.of(Cancelled) == []
    assert flow.record.kept == kept
    assert flow.step().kind is StepKind.CHANGE_HELD
