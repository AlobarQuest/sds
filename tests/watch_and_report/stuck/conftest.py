"""Watch and report's work stuck after a failed health check (D-154 addition 2, D-158, D-162), and
the Warden's retry of it, built entry by entry.

`BEFORE_THE_HOLD` holds each way the app isn't known to be back, and `AFTER_THE_HOLD` each way the
default branch didn't follow it, each with the line it's stuck with and the name of the reply it's
stuck on. GitHub's words are a marker. `retry` adds the Warden's retry to the record by hand,
naming the reply the work is stuck on. `after_retry` writes a call's name after a retry out here, so
a test doesn't read it from the code it checks.
"""

from collections.abc import Callable

from sds.modules.github.revert_answers import Why
from sds.modules.github.write_answers import Why as PutWhy
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Retried
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.app_back import (
    ANOTHER_COMMIT_LINE,
    NOT_BACK_LINE,
    REFUSED_LINE,
    ROLLBACK_DEPLOY,
    ROLLBACK_HEALTH,
    ROLLBACK_READ,
    RUNNING,
    STILL_FAILING_LINE,
    UNREAD_LINE,
)
from sds.watch_and_report.revert import (
    CHECK_FAILED_LINE,
    CHECKS,
    CHECKS_UNFINISHED_LINE,
    OTHER_FILES_LINE,
    PUT,
    PUT_REFUSED_LINE,
    REVERT,
    REVERT_REFUSED_LINE,
    UNCHECKED_LINE,
)
from tests.orchestrator.conftest import START
from tests.watch_and_report.conftest import (
    CHECKS_COULDNT,
    CHECKS_FAILED,
    CHECKS_NOT_DONE,
    COMMIT,
    COULDNT,
    DEPLOY_REFUSED,
    FAILED,
    MARKER,
    NOT_REVERTED,
    OTHER,
    PUT_COULDNT,
    PUT_OTHER_FILES,
    WORK,
    AtWatch,
    back_due,
    checks_due,
    checks_reply,
    deploy_due,
    deploy_reply,
    health_again_due,
    health_reply,
    put_due,
    put_refused,
    put_reply,
    read_reply,
    refused,
    revert_due,
    revert_reply,
    rollback_due,
)

WARDEN = Actor(ActorKind.WARDEN, "the Warden")
Way = tuple[Callable[[], AtWatch], str, str]


def after_retry(name: str, number: int) -> str:
    return f"{name}, after the Warden's retry {number}"


def last_try(name: str) -> str:
    return f"{name}, try {TRIES}"


def each_try(at: AtWatch, name: str, reply: Reply) -> AtWatch:
    """`reply`, the module's own couldn't check, to every try of the call named `name`."""
    for number in range(1, TRIES + 1):
        at.takes(name if number == 1 else f"{name}, try {number}", reply)
    return at


def past(at: AtWatch) -> AtWatch:
    at.past_limit = True
    return at


def another_commit() -> AtWatch:
    """The app reports a commit that's neither the merged one nor the one before it."""
    return rollback_due().takes(RUNNING, read_reply(OTHER))


def refused_deploy() -> AtWatch:
    """The landlord refused the rollback's deploy."""
    return deploy_due().takes(ROLLBACK_DEPLOY, deploy_reply(DEPLOY_REFUSED))


def refused_revert(why: Why = Why.GITHUB) -> AtWatch:
    """The revert refused for `why`, with GitHub's words the marker when it's GitHub's own."""
    words = MARKER if why is Why.GITHUB else None
    return revert_due().takes(REVERT, revert_reply(refused(why, githubs_reason=words)))


def failed_check() -> AtWatch:
    """A required check failed on the revert."""
    return checks_due().takes(CHECKS, checks_reply(CHECKS_FAILED))


def refused_put(why: PutWhy = PutWhy.GITHUB) -> AtWatch:
    """The default branch's move refused for `why`, with GitHub's words the marker when it's its
    own."""
    words = MARKER if why is PutWhy.GITHUB else None
    return put_due().takes(PUT, put_reply(put_refused(why, githubs_reason=words)))


BEFORE_THE_HOLD: dict[str, Way] = {
    "the app reports another commit": (another_commit, ANOTHER_COMMIT_LINE, RUNNING),
    "what the app runs unread": (
        lambda: each_try(rollback_due(), RUNNING, read_reply(None)),
        UNREAD_LINE,
        last_try(RUNNING),
    ),
    "deploy refused": (refused_deploy, REFUSED_LINE, ROLLBACK_DEPLOY),
    "the app isn't back in time": (
        lambda: past(back_due().takes(ROLLBACK_READ, read_reply(COMMIT))),
        NOT_BACK_LINE,
        ROLLBACK_READ,
    ),
    "the read after the deploy unread": (
        lambda: each_try(back_due(), ROLLBACK_READ, read_reply(None)),
        NOT_BACK_LINE,
        last_try(ROLLBACK_READ),
    ),
}
AFTER_THE_HOLD: dict[str, Way] = {
    "the app back still fails": (
        lambda: health_again_due().takes(ROLLBACK_HEALTH, health_reply(FAILED)),
        STILL_FAILING_LINE,
        ROLLBACK_HEALTH,
    ),
    "the app back unread": (
        lambda: each_try(health_again_due(), ROLLBACK_HEALTH, health_reply(COULDNT)),
        STILL_FAILING_LINE,
        last_try(ROLLBACK_HEALTH),
    ),
    **{
        f"revert refused: {why.name}": (
            (lambda why=why: refused_revert(why)),
            REVERT_REFUSED_LINE,
            REVERT,
        )
        for why in Why
    },
    "revert unread": (
        lambda: each_try(revert_due(), REVERT, revert_reply(NOT_REVERTED)),
        UNCHECKED_LINE,
        last_try(REVERT),
    ),
    "check failed": (failed_check, CHECK_FAILED_LINE, CHECKS),
    "checks not done in time": (
        lambda: past(checks_due().takes(CHECKS, checks_reply(CHECKS_NOT_DONE))),
        CHECKS_UNFINISHED_LINE,
        CHECKS,
    ),
    "checks unread": (
        lambda: each_try(checks_due(), CHECKS, checks_reply(CHECKS_COULDNT)),
        UNCHECKED_LINE,
        last_try(CHECKS),
    ),
    **{
        f"put refused: {why.name}": ((lambda why=why: refused_put(why)), PUT_REFUSED_LINE, PUT)
        for why in PutWhy
    },
    "merged with other files": (
        lambda: put_due().takes(PUT, put_reply(PUT_OTHER_FILES)),
        OTHER_FILES_LINE,
        PUT,
    ),
    "put unread": (
        lambda: each_try(put_due(), PUT, put_reply(PUT_COULDNT)),
        UNCHECKED_LINE,
        last_try(PUT),
    ),
}
STUCK: dict[str, Way] = {**BEFORE_THE_HOLD, **AFTER_THE_HOLD}


def retry(at: AtWatch, call_name: str) -> AtWatch:
    """The Warden's retry at Watch and report, naming `call_name`. It restarts the time limit."""
    at.past_limit = False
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
