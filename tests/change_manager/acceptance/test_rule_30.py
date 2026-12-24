"""Rule 30, the place's part: whether the client may accept, and why not, come from outside Change
Manager, so a place missing either key, or with either of another type, couldn't check."""

import pytest

from sds.instance.web import wire
from sds.intake.answers import Taken
from tests.change_manager.acceptance.conftest import AT_THE_GATE
from tests.change_manager.conftest import read_work


def read_with_place(caller, instance, token, read_body, place):
    read_body[wire.WORKS][0][wire.PLACE] = place
    instance.replies(200, read_body)
    return read_work(caller, token)


def test_rule_30_a_place_in_its_form_is_read(caller, instance, token, read_body):
    answer = read_with_place(caller, instance, token, read_body, AT_THE_GATE)
    assert answer.taken is Taken.STORED
    work = answer.given
    assert (work.place.may_accept, work.place.refusal) == (True, None)


@pytest.mark.parametrize("key", [wire.MAY_ACCEPT, wire.REFUSAL])
def test_rule_30_a_place_missing_either_key_couldnt_check(caller, instance, token, read_body, key):
    place = {name: value for name, value in AT_THE_GATE.items() if name != key}
    answer = read_with_place(caller, instance, token, read_body, place)
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.given is None


@pytest.mark.parametrize(
    ("key", "to"),
    [
        (wire.MAY_ACCEPT, 1),
        (wire.MAY_ACCEPT, None),
        (wire.MAY_ACCEPT, "true"),
        (wire.REFUSAL, 3),
        (wire.REFUSAL, False),
        (wire.REFUSAL, ["NOT_WAITING"]),
    ],
)
def test_rule_30_either_key_of_another_type_couldnt_check(
    caller, instance, token, read_body, key, to
):
    answer = read_with_place(caller, instance, token, read_body, AT_THE_GATE | {key: to})
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.given is None
