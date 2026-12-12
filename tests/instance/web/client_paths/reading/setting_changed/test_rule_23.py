"""Rule 23 for the read route's setting changed but not deployed: the field is true, false, or
null, and the place names no setting and holds no value."""

import json

from tests.instance.web.client_paths.reading.merged_not_deployed.conftest import place_in_the_reply
from tests.release.after_the_merge.sets.conftest import (
    FIRST,
    REFUSED_SET,
    SECOND,
    SET_SECOND,
    VALUE_MARK,
)
from tests.release.not_deployed.conftest import closed
from tests.release.not_deployed.settings.conftest import ran_to


def test_rule_23_the_place_names_no_setting_and_holds_no_value():
    setting = ran_to(SET_SECOND, {SET_SECOND: REFUSED_SET}, steps=2)
    place = place_in_the_reply(closed(setting.flow.record.entries(setting.flow.work)))
    assert place["setting_changed_but_not_deployed"] is True
    said = json.dumps(place)
    assert not any(held in said for held in (FIRST, SECOND, VALUE_MARK))
