"""Rule 23 for the read route's settings changed but not deployed: the place names each one, and
holds no value."""

import json

from tests.instance.web.client_paths.reading.merged_not_deployed.conftest import place_in_the_reply
from tests.release.after_the_merge.sets.conftest import (
    FIRST,
    REFUSED_SET,
    SET_SECOND,
    VALUE_MARK,
)
from tests.release.not_deployed.conftest import closed
from tests.release.not_deployed.settings.conftest import ran_to


def test_rule_23_the_place_names_the_setting_changed_and_holds_no_value():
    setting = ran_to(SET_SECOND, {SET_SECOND: REFUSED_SET}, steps=2)
    place = place_in_the_reply(closed(setting.flow.record.entries(setting.flow.work)))
    assert place["setting_changed_but_not_deployed"] == [FIRST]
    assert VALUE_MARK not in json.dumps(place)
