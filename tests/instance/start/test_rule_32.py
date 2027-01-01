"""Rule 32, at the instance's start: settings that are each in range and don't fit together refuse
the start."""

from sds.make.launch_settings import INSTALL_TIME_LIMIT, LAUNCH_TIME_LIMIT


def test_rule_32_settings_that_dont_fit_together_refuse_the_start(refused, values):
    [problem] = refused(**{INSTALL_TIME_LIMIT.name: values[LAUNCH_TIME_LIMIT.name]})
    assert INSTALL_TIME_LIMIT.name in problem
