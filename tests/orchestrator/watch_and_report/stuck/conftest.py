"""Work stuck at Watch and report on the conveyor, after its failed health check: the rollback
refused, the head moved off the revert, or the revert's deploy refused (D-154 addition 2, D-158,
D-162). `retry` adds the Warden's retry to the record by hand; `close` and `wardens_retry` send the
Warden's act through its path, at the flow's time.

The close's account is written out here, so a test doesn't read it from the code it checks.
"""

from datetime import timedelta

from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_writer import round_branch
from sds.modules.github.revert_answers import Why
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Retried, Stuck
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.stages import Stage
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD
from tests.orchestrator.close.conftest import KnowsOneToken
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import (
    DEPLOY_REFUSED,
    FAILED,
    HEAD,
    HEAD_MOVED,
    MARKER,
    PASSED,
    REVERT_COMMIT,
    refused,
)

WAYS = ["revert", "head", "deploy"]
TOKEN = SecretValue("made-up-token-the-area-makes-up")
STILL_RUNNING = "the app is still running the failed release"
NOT_WRITTEN = f"the revert wasn't written; {STILL_RUNNING}"
NOT_DEPLOYED = f"the revert {REVERT_COMMIT} was written but not deployed; {STILL_RUNNING}"

# What arrived from outside SDS, which no stuck entry says.
OUTSIDE = (MARKER, HEAD, *(why.value for why in Why), *(refusal.value for refusal in Refusal))


def stuck_on_the(way, branch_left=False):
    """Work Release deployed whose health read failed, stepped until it's stuck the `way` named,
    with the name of the reply it's stuck on. With `branch_left`, the round branch's delete leaves
    it, since its head isn't SDS's commit."""
    watching = Watching(deployed=True).merges_after_a_health_read()
    if branch_left:
        watching.deletes = {round_branch(watching.flow.work_name(), 1): (BranchDelete.LEFT, HEAD)}
    watching.reads = [COMMIT, REVERT_COMMIT]
    watching.healths = [PASSED, FAILED]
    stuck_again(watching, way)
    return watching, {"revert": REVERT, "head": REVERT_HEAD, "deploy": REVERT_DEPLOY}[way]


def stuck_again(watching, way):
    """Step `watching`'s work until it's stuck the `way` named."""
    if way == "revert":
        watching.reverts = [refused(Why.GITHUB, githubs_reason=MARKER)]
    elif way == "head":
        watching.heads = [HEAD_MOVED]
    else:
        watching.deploys = [DEPLOY_REFUSED]
    assert watching.run().kind is StepKind.STUCK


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


def rollback_said(way):
    """What the close's account says of the rollback, for work stuck the `way` named."""
    return NOT_WRITTEN if way == "revert" else NOT_DEPLOYED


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
    return retry_the_work(flow.record, KnowsOneToken(TOKEN), arrived, limits=flow.limits)
