"""When Verify doesn't ask whether the rebuilt change is the same. Where there's nothing to compare
in a rebuilt round of work someone asked for, the done line says the change couldn't be compared,
so the client is asked again (D-136). Anywhere else, and on any line but done, there's no call and
no fact, as before."""

import pytest

from sds.make.candidate import Candidate
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import REBUILT_CHANGE, RebuiltChange
from sds.orchestrator.stages import Stage
from sds.verify.stage import CouldntCheckError
from tests.orchestrator.verify.conftest import APPROVED_FILE, BASE, COMMIT, OFF_FILE
from tests.orchestrator.verify.rebuilt.conftest import SECOND, STATEMENT_ONLY

COULDNT_BE_COMPARED = (REBUILT_CHANGE.said(RebuiltChange.COULDNT_BE_COMPARED),)


def round_2_line(rebuilding):
    line = rebuilding.line_in(2)
    assert line is not None
    return line


@pytest.mark.parametrize(
    ("first", "second", "accepted"),
    [
        (None, SECOND, None),
        (STATEMENT_ONLY, SECOND, "the client"),
        (None, STATEMENT_ONLY, "the client"),
        (None, Candidate(commit=COMMIT, base=BASE), "the client"),
    ],
    ids=[
        "no round has the client's acceptance",
        "the accepted round's candidate has no commit",
        "the rebuilt round's candidate has no commit",
        "both rounds are one base and commit",
    ],
)
def test_nothing_to_compare_is_couldnt_be_compared_with_no_call(
    rebuilding, first, second, accepted
):
    rebuilding.verified(first)
    rebuilding.rebuild(second, accepted=accepted)
    rebuilding.to_the_comparison()
    assert rebuilding.same_change_calls() == []
    line = round_2_line(rebuilding)
    assert line.outcome is Outcome.DONE
    assert line.facts == COULDNT_BE_COMPARED


def test_work_something_happened_to_start_makes_no_call_and_says_no_fact(rebuilding_happened):
    rebuilding_happened.verified()
    rebuilding_happened.rebuild(SECOND, accepted=None)
    rebuilding_happened.to_the_comparison()
    assert rebuilding_happened.same_change_calls() == []
    line = round_2_line(rebuilding_happened)
    assert (line.outcome, line.facts) == (Outcome.DONE, ())


def test_a_round_after_a_failed_verify_isnt_rebuilt(rebuilding):
    flow = rebuilding.flow
    rebuilding.paths = frozenset({OFF_FILE})
    rebuilding.to_the_check()
    assert rebuilding.outcome() is Outcome.FAILED
    flow.run_to(Stage.MAKE)
    assert flow.visits()[-1] == (Stage.MAKE, 2)
    flow.record.add(rebuilding.made(SECOND, round=2))
    rebuilding.paths = frozenset({APPROVED_FILE})
    flow.run_to(Stage.VERIFY)
    rebuilding.to_the_comparison()
    assert rebuilding.same_change_calls() == []
    line = round_2_line(rebuilding)
    assert (line.outcome, line.facts) == (Outcome.DONE, ())


def test_a_release_that_failed_without_the_branch_moving_isnt_a_rebuild(rebuilding):
    rebuilding.verified()
    rebuilding.rebuild(SECOND, facts=())
    rebuilding.to_the_comparison()
    assert rebuilding.same_change_calls() == []
    line = round_2_line(rebuilding)
    assert (line.outcome, line.facts) == (Outcome.DONE, ())


def test_a_rebuilt_round_whose_checks_fail_makes_no_call(rebuilding):
    rebuilding.verified()
    rebuilding.rebuild(SECOND)
    rebuilding.paths = frozenset({OFF_FILE})
    rebuilding.to_the_comparison()
    assert rebuilding.same_change_calls() == []
    line = round_2_line(rebuilding)
    assert (line.outcome, line.facts) == (Outcome.FAILED, ())


def test_a_rebuilt_round_whose_checks_couldnt_check_makes_no_call(rebuilding):
    rebuilding.verified()
    rebuilding.rebuild(SECOND)
    rebuilding.read = "not a files read"
    flow = rebuilding.flow
    for kind in (StepKind.RAN, StepKind.REPLIED) * 2:
        assert flow.step().kind is kind
    rebuilding.raised(CouldntCheckError)
    assert rebuilding.same_change_calls() == []
    assert rebuilding.line_in(2) is None
