"""D-154 on the conveyor: for an app that passed its health read before the merge and fails it
after the set time, Watch and report reads what the app runs, has the landlord deploy the commit
before the merge, and reads until the app reports it. That gives back held: the step adds the `Held`
entry, by the instance, once, and says so as an alert. The next steps go on with the default branch:
the app's health, the revert on a branch of its own, its checks, the default branch's move, and the
delete of the revert's branch, each call and reply recorded. Then the work waits held, with no line
and no move. None of the rollback's reads wait the set time again.

The Warden's close of held work is kept, inside Watch and report's limit or past it (D-156), with
Watch and report's account naming the commit the app runs, and the work stays held with no line. The
client may cancel held work from the hold (D-156): the cancel is kept, with the same account, and
the work stays held with no line."""

import secrets
from datetime import timedelta

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Taken
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.branch_writer import revert_branch
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.cancel_my_work import CancelArrival, cancel_my_work
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed, Held, Moved, Replied
from sds.orchestrator.stages import Stage
from sds.watch_and_report.app_back import (
    ROLLBACK_DEPLOY,
    ROLLBACK_HEALTH,
    ROLLBACK_READ,
    RUNNING,
)
from sds.watch_and_report.read_again import READ
from sds.watch_and_report.revert import CHECKS, PUT, REVERT
from tests.orchestrator.cancel.conftest import KnowsOneToken as ClientsChecker
from tests.orchestrator.close.conftest import KnowsOneToken as WardensChecker
from tests.orchestrator.watch_and_report.conftest import MEMBER, WAIT, Watching, rolled_back
from tests.watch_and_report.conftest import BASE, REVERT_COMMIT

SECOND = timedelta(seconds=1)


def held_work():
    """Work held at Watch and report, whose default branch holds the revert."""
    watching = Watching(deployed=True).fails_and_goes_back()
    assert watching.rolls_back().kind is StepKind.CHANGE_HELD
    return watching


def test_a_failed_health_read_takes_the_app_back_then_the_default_branch():
    watching = Watching(deployed=True).fails_and_goes_back()
    flow = watching.run_to_watch_and_report()

    first = watching.run()

    [hold] = flow.of(Held)
    assert (hold.stage, hold.round, hold.by, hold.commit) == (
        Stage.WATCH_AND_REPORT,
        1,
        flow.orchestrator.instance,
        BASE,
    )
    assert (first.kind, first.reason, first.alert) == (StepKind.CHANGE_HELD, hold.said, True)
    names = [entry.call.name for entry in watching.calls()]
    assert names[-3:] == [RUNNING, ROLLBACK_DEPLOY, ROLLBACK_READ]
    [deploy] = watching.asked_of(SECRET_STORE)
    assert isinstance(deploy.call, ModuleCall)
    assert deploy.call.ask == deploy_call.ask("app-a-web", BASE)
    assert (deploy.call.may_act_on, deploy.call.may_delete) == ((MEMBER,), ())

    assert watching.run() == first

    follows = [entry.call.name for entry in watching.calls()][len(names) :]
    branch = revert_branch(flow.work_name(), 1)
    assert follows == [
        ROLLBACK_HEALTH,
        REVERT,
        CHECKS,
        PUT,
        asked_to_delete(branch, REVERT_COMMIT),
    ]
    replied = {entry.call_name for entry in flow.record.kept if isinstance(entry, Replied)}
    assert {*names, *follows} <= replied
    assert flow.of(Held) == [hold]
    assert watching.lines() == []
    assert flow.of(Moved)[-1].stage is Stage.WATCH_AND_REPORT


def test_held_work_past_its_limit_is_still_raised():
    watching = held_work()
    flow = watching.flow
    limit = flow.limits.of(Stage.WATCH_AND_REPORT)

    past = flow.orchestrator.past_limit(flow.work, watching.arrival() + limit + SECOND)

    assert past is not None
    assert past.stage is Stage.WATCH_AND_REPORT


def test_the_rollbacks_reads_dont_wait_again_after_the_merged_commits_read():
    watching = Watching(deployed=True, wait=WAIT).fails_and_goes_back()
    flow = watching.run_to_watch_and_report()
    flow.now = watching.arrival() + timedelta(seconds=WAIT)

    assert watching.rolls_back().kind is StepKind.CHANGE_HELD

    assert [entry.call.name for entry in watching.reads_asked()] == [READ, RUNNING, ROLLBACK_READ]


def test_the_wardens_close_of_held_work_is_kept_past_the_limit_and_the_work_stays_held():
    watching = held_work()
    flow = watching.flow
    token = SecretValue(f"made-up-{secrets.token_hex(16)}")
    checker = WardensChecker(token)
    past = watching.arrival() + flow.limits.of(Stage.WATCH_AND_REPORT) + SECOND

    answer = close_the_work(
        flow.record, checker, CloseArrival(flow.work, token, past), limits=flow.limits
    )
    flow.now = past
    steps = [flow.step() for _ in range(3)]

    assert answer.taken is Taken.STORED
    [closed] = flow.of(Closed)
    assert (closed.stage, closed.account) == (
        Stage.WATCH_AND_REPORT,
        rolled_back(flow),
    )
    [hold] = flow.of(Held)
    assert all((step.kind, step.reason) == (StepKind.CHANGE_HELD, hold.said) for step in steps)
    assert watching.lines() == []


def test_the_clients_cancel_of_held_work_is_kept_and_the_work_stays_held():
    watching = held_work()
    flow = watching.flow
    token = SecretValue(f"made-up-{secrets.token_hex(16)}")

    answer = cancel_my_work(
        flow.record, ClientsChecker(token), CancelArrival(work=flow.work, token=token, at=flow.now)
    )

    assert answer == STORED
    [cancelled] = flow.of(Cancelled)
    assert cancelled.account == rolled_back(flow)
    assert flow.step().kind is StepKind.CHANGE_HELD
    assert watching.lines() == []
