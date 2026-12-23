"""Rules 20 and 32 for the pause between the tries of a rotation's switch: it may be left out and
then has its default, one given narrows the code's range and never widens it, and a bad one refuses
the start, naming it. It fits any time limit Release has, and never refuses one."""

import pytest

from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.release.switch_pause import SWITCH_PAUSE, switch_pause

LIMIT = TIME_LIMIT_SETTING_OF[Stage.RELEASE].name


def test_rule_32_the_pause_has_a_default_and_only_narrows(read, refused):
    assert switch_pause(read()) == 300
    for value in (10, 600):
        assert switch_pause(read(**{SWITCH_PAUSE.name: str(value)})) == value
    for value in (0, 9, 601, "1.5", '"60"'):
        (problem,) = refused(**{SWITCH_PAUSE.name: str(value)})
        assert problem.startswith(f"{SWITCH_PAUSE.name}: ")


@pytest.mark.parametrize("limit", [1, 2, 600, 601, 1200])
def test_rule_32_the_pauses_always_end_within_releases_time_limit(read, limit):
    settings = read(**{SWITCH_PAUSE.name: "600", LIMIT: str(limit)})

    assert 0 <= (TRIES - 1) * switch_pause(settings) < limit
