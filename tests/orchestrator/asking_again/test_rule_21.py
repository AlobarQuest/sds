"""Rule 21 for a call's tries: the next try's name is worked out from the record, so a step run
again before a reply gives the same call."""

from sds.orchestrator.this_round import tries, try_name
from tests.orchestrator.asking_again.conftest import NAME, answered, called, given


def test_rule_21_a_try_with_no_reply_yet_gives_the_same_name_again():
    record = given(*answered(1), called(2))
    first, again = tries(record, NAME), tries(record, NAME)
    assert first == again
    assert first.asked_again(True) == try_name(NAME, 2)
