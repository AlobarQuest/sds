"""Work stuck at Watch and report on the conveyor, after its failed health check, on a step of the
rollback (D-154 addition 2, D-158, D-162). `BEFORE_THE_HOLD` are the ways the app isn't back, and
`AFTER_THE_HOLD` the ways the default branch didn't follow it, when the work is held. `retry` adds
the Warden's retry to the record by hand; `close` and `wardens_retry` send the Warden's act through
its path, at the flow's time.

The close's account is written out here, so a test doesn't read it from the code it checks.
"""

from datetime import timedelta

from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_writer import revert_branch, round_branch
from sds.modules.github.revert_answers import Why
from sds.modules.github.write_answers import Why as PutWhy
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Lifted, Retried, Stuck
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.stages import Stage
from sds.watch_and_report.app_back import ROLLBACK_DEPLOY, ROLLBACK_HEALTH, RUNNING
from sds.watch_and_report.revert import CHECKS, PUT, REVERT
from tests.orchestrator.close.conftest import KnowsOneToken
from tests.orchestrator.watch_and_report.conftest import Watching
from tests.watch_and_report.conftest import (
    BASE,
    CHECKS_FAILED,
    COMMIT,
    DEPLOY_REFUSED,
    FAILED,
    HEAD,
    MARKER,
    OTHER,
    PASSED,
    REVERT_COMMIT,
    put_refused,
    refused,
)

BEFORE_THE_HOLD = ["another commit", "deploy"]
AFTER_THE_HOLD = ["health", "revert", "checks", "put"]
WAYS = [*BEFORE_THE_HOLD, *AFTER_THE_HOLD]
STUCK_ON = {
    "another commit": RUNNING,
    "deploy": ROLLBACK_DEPLOY,
    "health": ROLLBACK_HEALTH,
    "revert": REVERT,
    "checks": CHECKS,
    "put": PUT,
}
TOKEN = SecretValue("made-up-token-the-area-makes-up")
STILL_RUNNING = "the app is still running the failed release"
NOT_DEPLOYED = "the rollback wasn't deployed and the revert wasn't written; "
BACK = f"the app runs the commit before the merge, {BASE}; "
NO_REVERT = (
    f"{BACK}no written revert is in the record, and the default branch still holds the merge"
)
NOT_MOVED = (
    f"{BACK}the revert {REVERT_COMMIT} was written, and the default branch wasn't moved to it"
)
SAID = {
    "another commit": f"{NOT_DEPLOYED}the app reported it runs the commit {OTHER}, not the merged "
    "one",
    "deploy": f"{NOT_DEPLOYED}{STILL_RUNNING}",
    "health": NO_REVERT,
    "revert": NO_REVERT,
    "checks": NOT_MOVED,
    "put": NOT_MOVED,
}

# What arrived from outside SDS, which no stuck entry says.
OUTSIDE = (
    MARKER,
    HEAD,
    *(each.value for whys in (Why, PutWhy, Refusal) for each in whys),
)


def stuck_on_the(way, branch_left=False):
    """Work Release deployed whose health read failed, stepped until it's stuck the `way` named,
    with the name of the reply it's stuck on. With `branch_left`, the round branch's delete leaves
    it, since its head isn't SDS's commit."""
    watching = Watching(deployed=True).fails_and_goes_back()
    if branch_left:
        watching.deletes = {round_branch(watching.flow.work_name(), 1): (BranchDelete.LEFT, HEAD)}
    if way in AFTER_THE_HOLD:
        assert watching.run().kind is StepKind.CHANGE_HELD
    stuck_again(watching, way, reads=[COMMIT, COMMIT, BASE])
    return watching, STUCK_ON[way]


def stuck_again(watching, way, reads=(COMMIT, BASE)):
    """Step `watching`'s work until it's stuck the `way` named; `reads` are the commits the app
    reports from here on, when the app isn't back yet."""
    watching.reads = [*reads]
    if way == "another commit":
        watching.reads = [*reads[:-2], OTHER]
    elif way == "deploy":
        watching.deploys = [DEPLOY_REFUSED]
    elif way == "health":
        watching.healths = [FAILED]
    elif way == "revert":
        watching.reverts = [refused(Why.GITHUB, githubs_reason=MARKER)]
    elif way == "checks":
        watching.checks = [CHECKS_FAILED]
    else:
        watching.puts = [put_refused(PutWhy.GITHUB, githubs_reason=MARKER)]
    assert watching.run().kind is StepKind.STUCK


def goes_on(watching):
    """What the stations answer from here on: the app reports the merged commit and then, once it's
    deployed, the one before the merge, and everything else is done."""
    watching.reads, watching.healths = [COMMIT, BASE], [PASSED]


def lift(watching):
    """The Warden's lift of the hold, added by hand."""
    flow = watching.flow
    flow.record.add(
        Lifted(work=flow.work, stage=Stage.WATCH_AND_REPORT, round=1, by=flow.warden, at=flow.now)
    )


def retry(watching):
    """The Warden's retry of the last stuck entry."""
    flow = watching.flow
    last = flow.of(Stuck)[-1]
    flow.record.add(
        Retried(
            work=flow.work,
            stage=Stage.WATCH_AND_REPORT,
            round=last.round,
            by=flow.warden,
            at=flow.now,
            call_name=last.call_name,
        )
    )
    return flow


def account(flow, way, round_said):
    """What the close's account says for work stuck the `way` named: how far the rollback got,
    `round_said`, what it says of the round branch, and that the rollback's branch, once it's
    written, is left."""
    said = [SAID[way], round_said]
    if way in ("checks", "put"):
        branch = revert_branch(flow.work_name(), 1)
        said.append(f"Watch and report left the rollback's branch {branch}")
    return "; ".join(said)


def deleted(flow, round=1):
    branch = round_branch(flow.work_name(), round)
    return f"Watch and report deleted the round branch {branch}, or found it gone"


def left(flow, round=1):
    return f"Watch and report left the round branch {round_branch(flow.work_name(), round)}"


def close(watching, later=timedelta(0)):
    """The Warden's close of `watching`'s work, through its path, `later` after the flow's time."""
    flow = watching.flow
    arrived = CloseArrival(work=flow.work, token=TOKEN, at=flow.now + later)
    return close_the_work(flow.record, KnowsOneToken(TOKEN), arrived, limits=flow.limits)


def wardens_retry(watching, later=timedelta(0)):
    """The Warden's retry of `watching`'s work, through its path, `later` after the flow's time."""
    flow = watching.flow
    arrived = RetryArrival(work=flow.work, token=TOKEN, at=flow.now + later, round=1)
    return retry_the_work(
        flow.record, KnowsOneToken(TOKEN), arrived, limits=flow.limits, draft_tries=flow.draft_tries
    )
