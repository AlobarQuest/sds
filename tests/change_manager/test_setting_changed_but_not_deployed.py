"""Change Manager's reader takes a place's settings changed but not deployed as a list of their
names, or null, the instance's couldn't check, and a place whose value is anything else, or that
doesn't hold it, couldn't check (rule 30)."""

import pytest

from sds.instance.web import wire
from tests.change_manager.test_reading import PLACE
from tests.change_manager.test_rule_30 import changed, couldnt, read_with


@pytest.mark.parametrize("said", [["PAGE_SIZE", "THEME"], [], None])
def test_the_names_and_null_are_read_as_they_are(caller, instance, token, work_body, said):
    place = PLACE | {wire.SETTING_CHANGED_BUT_NOT_DEPLOYED: said}
    answer = read_with(caller, instance, token, changed(work_body, wire.WORK, wire.PLACE, to=place))
    work = answer.given
    assert work.place is not None
    names = work.place.setting_changed_but_not_deployed
    assert names == (None if said is None else tuple(said))


@pytest.mark.parametrize("said", ["true", True, False, 0, 1, {}, [1], [" "], [["THEME"]]])
def test_anything_else_couldnt_check(caller, instance, token, work_body, said):
    place = PLACE | {wire.SETTING_CHANGED_BUT_NOT_DEPLOYED: said}
    assert couldnt(
        read_with(caller, instance, token, changed(work_body, wire.WORK, wire.PLACE, to=place))
    )


def test_a_place_without_it_couldnt_check(caller, instance, token, work_body):
    place = {
        key: value for key, value in PLACE.items() if key != wire.SETTING_CHANGED_BUT_NOT_DEPLOYED
    }
    assert couldnt(
        read_with(caller, instance, token, changed(work_body, wire.WORK, wire.PLACE, to=place))
    )
