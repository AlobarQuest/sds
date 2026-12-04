"""Rule 20, the orchestrator's part at Propose: it's built only with a size limit the setting
allows, and a refusal names the setting."""

import pytest

from sds.propose.size_limit import MOST_ITEMS, SIZE_LIMIT


@pytest.mark.parametrize("value", [0, -1, MOST_ITEMS + 1, True, 2.0, "3", None])
def test_rule_20_a_size_limit_the_setting_doesnt_allow_is_refused_by_its_name(flow, value):
    flow.size_limit = value
    with pytest.raises(ValueError, match=SIZE_LIMIT.name):
        flow.step()


@pytest.mark.parametrize("value", [1, MOST_ITEMS])
def test_rule_20_a_size_limit_the_setting_allows_builds_it(flow, value):
    flow.size_limit = value
    assert flow.orchestrator.size_limit == value
