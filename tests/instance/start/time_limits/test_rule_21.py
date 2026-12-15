"""Rule 21 for the stages' time limits: every stage has exactly one, and the instance's start reads
it."""

from sds.instance.the_instances_settings import THE_INSTANCES_SETTINGS
from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF, TIME_LIMIT_SETTINGS
from sds.orchestrator.stages import Stage


def test_rule_21_every_stage_has_exactly_one_time_limit_setting_read_at_start(read):
    assert tuple(TIME_LIMIT_SETTING_OF) == tuple(Stage)
    assert TIME_LIMIT_SETTINGS == tuple(TIME_LIMIT_SETTING_OF.values())
    assert len({setting.name for setting in TIME_LIMIT_SETTINGS}) == len(Stage)
    for setting in TIME_LIMIT_SETTINGS:
        assert THE_INSTANCES_SETTINGS.count(setting) == 1
    settings = read()
    assert all(settings.value_of(setting) > 0 for setting in TIME_LIMIT_SETTINGS)
