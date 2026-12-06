"""Rule 37's attempts count failed rounds only: a round rebuilt because the default branch moved is
never counted, and a failed one is counted once."""

from sds.orchestrator.budget import Budget
from sds.orchestrator.entries import Outcome
from sds.orchestrator.next_move import MoveTo, Stop, next_move
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.branch_moved.conftest import line, moved, place_at

ONE = Budget(attempts=1, cost=100)
TWO = Budget(attempts=2, cost=100)


def test_one_attempt_a_branch_move_and_then_a_failed_verify_stops(flow):
    release = place_at(flow, Stage.RELEASE, line=line(flow))
    assert next_move(release, Outcome.FAILED, ONE) == MoveTo(Stage.MAKE, 2)
    verify = place_at(flow, Stage.VERIFY, round=2, rebuilt_rounds=(2,))
    assert next_move(verify, Outcome.FAILED, ONE) == Stop("all 1 attempts failed")


def test_the_count_is_read_from_the_record(flow):
    entries = (
        moved(flow, Stage.RELEASE, 1),
        line(flow),
        moved(flow, Stage.MAKE, 2),
        moved(flow, Stage.VERIFY, 2),
        line(flow, Stage.VERIFY, 2),
    )
    place = where_it_stands(flow.work, entries)
    assert next_move(place, Outcome.FAILED, ONE) == Stop("all 1 attempts failed")


def test_a_failed_make_in_a_rebuilt_round_is_counted(flow):
    make = place_at(flow, Stage.MAKE, round=2, rebuilt_rounds=(2,))
    assert next_move(make, Outcome.FAILED, ONE) == Stop("all 1 attempts failed", (Stage.VERIFY,))


def test_two_attempts_two_branch_moves_and_one_failed_round_go_round_again(flow):
    verify = place_at(flow, Stage.VERIFY, round=3, rebuilt_rounds=(2, 3))
    assert next_move(verify, Outcome.FAILED, TWO) == MoveTo(Stage.MAKE, 4)


def test_two_attempts_two_branch_moves_and_two_failed_rounds_stop(flow):
    verify = place_at(flow, Stage.VERIFY, round=4, rebuilt_rounds=(2, 3))
    assert next_move(verify, Outcome.FAILED, TWO) == Stop("all 2 attempts failed")


def test_with_no_rebuilt_round_the_count_is_the_round(flow):
    verify = place_at(flow, Stage.VERIFY, round=2)
    assert next_move(verify, Outcome.FAILED, TWO) == Stop("all 2 attempts failed")
