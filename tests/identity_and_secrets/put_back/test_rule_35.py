"""Rule 35, for a put-back: the Warden's stop is asked right before the place, and holds it."""

import pytest

from sds.identity_and_secrets.put_back import PutBackAnswer
from sds.orchestrator.stop import Switch


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_the_stop_holds_the_place_once_all_else_is_ready(scene, switch):
    scene.stop.switch = switch

    assert scene.put_back.run() is PutBackAnswer.HELD
    assert scene.places == []
    # Asked once, after the store was read, so nothing slow stands between it and the place.
    assert scene.stop.asked_after == [["read"]]
