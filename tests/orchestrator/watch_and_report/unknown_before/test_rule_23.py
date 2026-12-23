"""Rule 23 and D-157 A on the conveyor: what a reply said goes no further than the reply. The
Warden's close of unknown-before work, its retry's refusal, and the stuck entry after a refused
rollback hold neither the health reply's address nor GitHub's words, which stand in here for a
secret a reply could hold."""

from sds.intake.answers import STORED
from sds.modules.github.revert_answers import Why
from sds.modules.health import call as health
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Stuck
from tests.orchestrator.watch_and_report.stuck.conftest import close, wardens_retry
from tests.orchestrator.watch_and_report.unknown_before.conftest import (
    A_STATEMENT,
    failing,
    past,
)
from tests.watch_and_report.conftest import FAILED, HOST, MARKER, refused

OUTSIDE = (HOST, "/health", health.FAILED_READ, MARKER)


def holds_none(text):
    assert all(each not in text for each in OUTSIDE)


def test_rule_23_the_close_holds_nothing_a_reply_said():
    watching = failing()
    watching.flow.now = past(watching)
    assert close(watching) == STORED
    [closed] = watching.flow.of(Closed)
    holds_none(repr(closed))


def test_rule_23_a_refused_retry_holds_nothing_a_reply_said():
    watching = failing(FAILED, A_STATEMENT)
    watching.flow.now = past(watching)
    holds_none(wardens_retry(watching).reason)


def test_rule_23_the_stuck_entry_after_the_retry_holds_none_of_githubs_words():
    watching = failing()
    watching.flow.now = past(watching)
    assert wardens_retry(watching) == STORED
    watching.reverts = [refused(Why.GITHUB, githubs_reason=MARKER)]
    assert watching.rolls_back().kind is StepKind.STUCK
    [stuck] = watching.flow.of(Stuck)
    holds_none(repr(stuck))
