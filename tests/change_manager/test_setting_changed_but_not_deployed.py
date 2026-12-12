"""Change Manager's reader takes a place's setting changed but not deployed as true, false, or
null, the instance's couldn't check, and a place whose value is of any other type, or that doesn't
hold it, couldn't check (rule 30)."""

import pytest

from sds.instance.web import wire
from tests.change_manager.test_reading import PLACE
from tests.change_manager.test_rule_30 import changed, couldnt, read_with


@pytest.mark.parametrize("said", [True, False, None])
def test_true_false_and_null_are_read_as_they_are(caller, instance, token, read_body, said):
    place = PLACE | {wire.SETTING_CHANGED_BUT_NOT_DEPLOYED: said}
    answer = read_with(
        caller, instance, token, changed(read_body, wire.WORKS, 0, wire.PLACE, to=place)
    )
    [work] = answer.works
    assert work.place is not None
    assert work.place.setting_changed_but_not_deployed is said


@pytest.mark.parametrize("said", ["true", 0, 1, [], {}])
def test_any_other_type_couldnt_check(caller, instance, token, read_body, said):
    place = PLACE | {wire.SETTING_CHANGED_BUT_NOT_DEPLOYED: said}
    assert couldnt(
        read_with(caller, instance, token, changed(read_body, wire.WORKS, 0, wire.PLACE, to=place))
    )


def test_a_place_without_it_couldnt_check(caller, instance, token, read_body):
    place = {
        key: value for key, value in PLACE.items() if key != wire.SETTING_CHANGED_BUT_NOT_DEPLOYED
    }
    assert couldnt(
        read_with(caller, instance, token, changed(read_body, wire.WORKS, 0, wire.PLACE, to=place))
    )
