"""Watch and report's work stuck after a failed health check (D-154 addition 2, D-158, D-162), and
the Warden's retry of it, built entry by entry.

Each way to stuck is the rollback's refusal, with GitHub's words a marker; a head read after the
revert that isn't the revert commit; or the landlord's refusal of the revert's deploy. `retry` adds
the Warden's retry to the record by hand, naming the reply the work is stuck on; the path that
makes one is piece 3's. `after_retry` writes a call's name after a retry out here, so a test doesn't
read it from the code it checks.
"""

from collections.abc import Callable

from sds.modules.github.revert_answers import Why
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Retried
from sds.orchestrator.stages import Stage
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD
from tests.orchestrator.conftest import START
from tests.watch_and_report.conftest import (
    DEPLOY_REFUSED,
    HEAD_MOVED,
    MARKER,
    WORK,
    WRITTEN,
    AtWatch,
    deploy_due,
    deploy_reply,
    head_reply,
    refused,
    revert_due,
    revert_reply,
)

WARDEN = Actor(ActorKind.WARDEN, "the Warden")


def after_retry(name: str, number: int) -> str:
    return f"{name}, after the Warden's retry {number}"


def refused_revert(why: Why = Why.GITHUB) -> AtWatch:
    """The rollback refused for `why`, with GitHub's words the marker when it's GitHub's own."""
    words = MARKER if why is Why.GITHUB else None
    return revert_due().reply(REVERT, revert_reply(refused(why, githubs_reason=words)))


def moved_head() -> AtWatch:
    """The revert written, and the head read after it gave another commit."""
    return (
        revert_due().reply(REVERT, revert_reply(WRITTEN)).reply(REVERT_HEAD, head_reply(HEAD_MOVED))
    )


def refused_deploy() -> AtWatch:
    """The revert written and the head its commit, and the landlord refused its deploy."""
    return deploy_due().reply(REVERT_DEPLOY, deploy_reply(DEPLOY_REFUSED))


# Each way to stuck, with the name of the reply it's stuck on.
STUCK: dict[str, tuple[Callable[[], AtWatch], str]] = {
    **{
        f"revert refused: {why.name}": ((lambda why=why: refused_revert(why)), REVERT)
        for why in Why
    },
    "head moved": (moved_head, REVERT_HEAD),
    "deploy refused": (refused_deploy, REVERT_DEPLOY),
}


def retry(at: AtWatch, call_name: str) -> AtWatch:
    """The Warden's retry at Watch and report, naming `call_name`."""
    at.extra.append(
        Retried(
            work=WORK,
            stage=Stage.WATCH_AND_REPORT,
            round=at.round,
            by=WARDEN,
            at=START,
            call_name=call_name,
        )
    )
    return at
