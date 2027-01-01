"""Rule 32, the record's part: no entry turns off a house rule that can't be turned off, whatever
made it, so no reader of the record finds one off."""

import pytest

from sds.members_and_directives.house_rules import HOUSE_RULES
from tests.record.member_parts.test_rule_8 import switched


@pytest.mark.parametrize(
    "number", [rule.number for rule in HOUSE_RULES if not rule.can_be_turned_off]
)
def test_rule_32_no_entry_switches_a_house_rule_thats_always_on(number):
    with pytest.raises(ValueError):
        switched(rule=number)
