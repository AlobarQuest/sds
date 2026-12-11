"""Rule 20, the orchestrator's part at Watch and report: it's built only with a wait the setting
allows, and a refusal names the setting."""

import pytest

from sds.watch_and_report.wait import A_DAY, WAIT


@pytest.mark.parametrize("value", [-1, A_DAY + 1, True, 2.0, "3", None])
def test_rule_20_a_wait_the_setting_doesnt_allow_is_refused_by_its_name(flow, value):
    flow.wait = value
    with pytest.raises(ValueError, match=WAIT.name):
        flow.step()


@pytest.mark.parametrize("value", [0, 1, 3599])
def test_rule_20_a_wait_the_setting_allows_builds_it(flow, value):
    flow.wait = value
    assert flow.orchestrator.wait == value
