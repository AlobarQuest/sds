"""D-158, D-162: the close's account of a rollback never says a step wasn't done that was, or that
may have been, whatever came after it: a later try, or the Warden's retry, which asks under new
names."""

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed
from sds.watch_and_report.app_back import RUNNING
from tests.orchestrator.watch_and_report.conftest import OTHER, Watching, later
from tests.orchestrator.watch_and_report.stuck.conftest import (
    MARKER,
    close,
    stuck_on_the,
    wardens_retry,
)
from tests.watch_and_report.conftest import (
    COMMIT,
    PUT_COULDNT,
    PUT_OTHER_FILES,
    PutWhy,
    put_refused,
)


def account_of(watching):
    assert close(watching) == STORED
    [closed] = watching.flow.of(Closed)
    assert closed.account is not None
    return closed.account


def test_a_revert_merged_with_other_files_is_said_to_have_merged():
    watching = Watching(deployed=True).fails_and_goes_back()
    watching.puts = [PUT_OTHER_FILES]
    assert watching.rolls_back().kind is StepKind.STUCK

    said = account_of(watching)

    assert "merged, and the default branch's files aren't the ones it holds" in said
    assert "wasn't moved" not in said


def test_a_move_that_couldnt_be_checked_stays_unknown_after_the_retry_is_refused():
    watching = Watching(deployed=True).fails_and_goes_back()
    watching.puts = [PUT_COULDNT] * 3
    assert watching.rolls_back().kind is StepKind.STUCK
    assert wardens_retry(watching) == STORED
    watching.puts = [put_refused(PutWhy.GITHUB, githubs_reason=MARKER)]
    assert watching.run().kind is StepKind.STUCK

    said = account_of(watching)

    assert "SDS couldn't check whether the default branch was moved to it" in said


def test_a_deploy_that_started_is_said_to_have_after_the_retry():
    """The app reports another commit after the deploy, past the limit; after the retry, the read
    before the rollback finds that commit too."""
    watching = Watching(deployed=True).fails_and_goes_back()
    flow = watching.flow
    watching.reads = [COMMIT, COMMIT, OTHER]
    assert watching.run().kind is StepKind.WAITING
    flow.now = later(flow, flow.limits.of(flow.visits()[-1][0]).total_seconds() + 1)
    watching.reads = [OTHER]
    assert watching.run().kind is StepKind.STUCK
    assert wardens_retry(watching) == STORED
    watching.reads = [OTHER]
    assert watching.run().kind is StepKind.STUCK
    assert watching.calls()[-1].name.startswith(RUNNING)

    said = account_of(watching)

    assert "the rollback's deploy started" in said
    assert "wasn't deployed" not in said


def test_a_plain_refusal_is_still_said_to_have_moved_nothing():
    watching, _ = stuck_on_the("put")
    assert "the default branch wasn't moved to it" in account_of(watching)
