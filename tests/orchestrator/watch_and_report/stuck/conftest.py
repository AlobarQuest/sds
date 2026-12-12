"""Work stuck at Watch and report on the conveyor, after its failed health check: the rollback
refused, the head moved off the revert, or the revert's deploy refused (D-154 addition 2, D-158,
D-162). The Warden's retry is added to the record by hand; piece 3 builds the path that makes it.
"""

from sds.identity_and_secrets.landlord_replies import Refusal
from sds.modules.github.revert_answers import Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Retried, Stuck
from sds.orchestrator.stages import Stage
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD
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

# What arrived from outside SDS, which no stuck entry says.
OUTSIDE = (MARKER, HEAD, *(why.value for why in Why), *(refusal.value for refusal in Refusal))


def stuck_on_the(way):
    """Work Release deployed whose health read failed, stepped until it's stuck the `way` named,
    with the name of the reply it's stuck on."""
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads = [COMMIT, REVERT_COMMIT]
    watching.healths = [PASSED, FAILED]
    name = {"revert": REVERT, "head": REVERT_HEAD, "deploy": REVERT_DEPLOY}[way]
    if way == "revert":
        watching.reverts = [refused(Why.GITHUB, githubs_reason=MARKER)]
    elif way == "head":
        watching.heads = [HEAD_MOVED]
    else:
        watching.deploys = [DEPLOY_REFUSED]
    assert watching.run().kind is StepKind.STUCK
    return watching, name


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
