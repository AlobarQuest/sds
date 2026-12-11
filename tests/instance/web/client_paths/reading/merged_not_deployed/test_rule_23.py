"""Rule 23 for the read route's merged but not deployed: the field is true, false, or null, and the
place holds no commit, branch, or text the write's reply gave."""

import json

import pytest

from tests.instance.web.client_paths.reading.merged_not_deployed.conftest import place_in_the_reply
from tests.release.conftest import ANSWERS, BASE, COMMIT, MARKER, TIP, AtRelease, put_reply
from tests.release.not_deployed.conftest import closed


@pytest.mark.parametrize("answer", ANSWERS)
def test_rule_23_the_place_holds_nothing_the_writes_reply_gave(answer):
    entries = closed(AtRelease().reply(put_reply(ANSWERS[answer])).entries())
    place = place_in_the_reply(entries)
    assert place["merged_but_not_deployed"] in (True, False, None)
    said = json.dumps(place)
    assert not any(held in said for held in (COMMIT, BASE, TIP, MARKER))
