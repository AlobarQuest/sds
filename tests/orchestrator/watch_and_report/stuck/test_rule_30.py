"""Rule 30 and rule 23 on the conveyor: what arrived from outside SDS stays in the reply it arrived
in. The stuck entry after the failed health check, and what the step says, hold none of GitHub's
or the landlord's words, and nor do the Warden's close of it, its account, and Watch and report's
line after it."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.entries import Closed, Stuck
from tests.orchestrator.watch_and_report.stuck.conftest import (
    AFTER_THE_HOLD,
    OUTSIDE,
    WAYS,
    close,
    left,
    lift,
    stuck_on_the,
)


@pytest.mark.parametrize("way", WAYS)
def test_rule_30_the_stuck_entry_says_nothing_from_outside(way):
    watching, _ = stuck_on_the(way)

    [stuck] = watching.flow.of(Stuck)

    assert not [words for words in OUTSIDE if words in stuck.said]


@pytest.mark.parametrize("way", WAYS)
def test_rule_30_the_close_and_the_line_after_it_say_nothing_from_outside(way):
    watching, _ = stuck_on_the(way)
    assert close(watching) == STORED
    if way in AFTER_THE_HOLD:
        lift(watching)
    watching.run()

    [closed] = watching.flow.of(Closed)
    [line] = watching.lines()
    assert closed.account is not None
    assert not [words for words in OUTSIDE if words in closed.account]
    assert not [words for words in OUTSIDE if words in line.line]


@pytest.mark.parametrize("way", WAYS)
def test_rule_30_the_close_names_a_branch_left_and_not_the_head_github_reported(way):
    """The stage's own line names the head of a branch it left, read strictly as a commit (D-148);
    the close's account names the branch alone."""
    watching, _ = stuck_on_the(way, branch_left=True)
    assert close(watching) == STORED

    [closed] = watching.flow.of(Closed)
    assert closed.account is not None
    assert left(watching.flow) in closed.account
    assert not [words for words in OUTSIDE if words in closed.account]
