"""Rule 27 for a call's tries: a reply from another round never counts as a try in this one."""

from sds.orchestrator.this_round import TRIES, tries
from tests.orchestrator.asking_again.conftest import NAME, answered, given


def test_rule_27_an_earlier_rounds_tries_are_none_of_this_rounds():
    tried = tries(given(*answered(*range(1, TRIES + 1), round=1), round=2), NAME)
    assert tried.replied is None
    assert tried.next_name == NAME


def test_rule_27_an_earlier_rounds_tries_leave_this_rounds_all_to_use():
    earlier = answered(*range(1, TRIES + 1), round=1)
    tried = tries(given(*earlier, *answered(1, round=2), round=2), NAME)
    assert tried.replied == answered(1, round=2)[-1]
    assert tried.asked_again(True) is not None
