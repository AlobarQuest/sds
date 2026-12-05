"""Rule 16 for a call's tries: a reply a person gave for the module is never asked again, whatever
it says, since SDS doesn't take their word for it."""

from sds.orchestrator.this_round import tries
from tests.orchestrator.asking_again.conftest import NAME, PERSON, called, given, replied


def test_rule_16_a_persons_reply_is_never_asked_again():
    by_hand = replied(1, by=PERSON, stood_in_for="github")
    assert tries(given(called(1), by_hand), NAME).asked_again(True) is None
