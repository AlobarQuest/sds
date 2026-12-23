"""Three of the settings an instance starts without, beside the heartbeat's
(`heartbeat/test_rule_32.py`): each has its default when the file leaves it out,
and a bad value of one that's there refuses the start, naming it (rule 20)."""

import pytest

from sds.instance.alert_book import ALERT_AGAIN_AFTER
from sds.intake.npm_settings import NPM_READ_EVERY
from sds.watch_and_report.slower_reads import SLOWER_READ_EVERY

DEFAULTS = {ALERT_AGAIN_AFTER: 6 * 60 * 60, NPM_READ_EVERY: 6 * 60 * 60, SLOWER_READ_EVERY: 15 * 60}


def by_name(setting):
    return getattr(setting, "name", None)


@pytest.mark.parametrize(("setting", "default"), DEFAULTS.items(), ids=by_name)
def test_left_out_it_has_its_default_and_given_it_has_its_value(read, setting, default):
    assert read().value_of(setting) == default
    assert read(**{setting.name: "120"}).value_of(setting) == 120


@pytest.mark.parametrize("value", ["0", "59", "86401", "1.5", '"900"'])
@pytest.mark.parametrize("setting", DEFAULTS, ids=by_name)
def test_a_bad_value_refuses_and_is_named(refused, setting, value):
    (problem,) = refused(**{setting.name: value})
    assert problem.startswith(f"{setting.name}: ")
