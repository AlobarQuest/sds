"""Rule 21, the place ask's part: asking again does no harm.

Placing the same value again leaves the file as it was, so each ask sends its own POST and each is
answered placed. The caller reads the placed credential once for each ask, and keeps neither the
credential nor the value between asks.
"""

from sds.identity_and_secrets.landlord_place import Place
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.place.conftest import VALUE


def test_rule_21_asking_twice_sends_two_posts_each_answered_placed(place, landlord):
    first, second = place(), place()
    assert len(landlord.sent) == 2
    assert landlord.sent[0].json == landlord.sent[1].json
    assert first.answer is second.answer is Place.PLACED


def test_rule_21_the_caller_holds_neither_the_credential_nor_the_value_after_a_place(
    caller, place, placed
):
    place()
    place()
    assert placed.reads == 2
    held = vars(caller).values()
    assert not any(isinstance(each, SecretValue) for each in held)
    assert all(VALUE not in repr(each) for each in held)
