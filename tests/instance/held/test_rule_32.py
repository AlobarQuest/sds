"""Rule 32, the alarm's part: the alarm takes only a period the setting allows, so a period given to
it can't widen the code's range, and one outside it is refused by the setting's name."""

from datetime import timedelta

import pytest

from sds.instance.alarm import Alarm
from sds.instance.held_reraise import RAISE_HELD_AGAIN_AFTER, THIRTY_DAYS
from tests.instance.held.conftest import HELD, held


@pytest.mark.parametrize("period", [0, 59, THIRTY_DAYS + 1, 3600.0, "3600", None])
def test_rule_32_the_alarm_refuses_a_period_the_setting_doesnt_allow(
    orchestrator, sender, setup, period
):
    with pytest.raises(ValueError, match=RAISE_HELD_AGAIN_AFTER.name):
        Alarm(orchestrator, sender, setup, period)


@pytest.mark.parametrize("period", [60, THIRTY_DAYS])
def test_rule_32_a_period_at_the_settings_ends_raises_held_work_again_after_it(
    orchestrator, sender, setup, record, hub, start, period
):
    held(record, "work-a")
    alarm = Alarm(orchestrator, sender, setup, period)
    for at in (start + timedelta(seconds=period - 1), start + timedelta(seconds=period)):
        alarm.run(at, ["work-a"], {"work-a": HELD})
    keys = [sent["key"] for sent in hub.sent if ":held" in sent["key"]]
    assert keys == ["sds:work:work-a:held", "sds:work:work-a:held:r1"]
