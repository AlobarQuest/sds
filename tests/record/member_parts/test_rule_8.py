"""Rule 8: the house rules aren't the client's choice. The record holds a house rule's switch only
by the Warden, and only for house rules 4 and 5, which the model says can be turned off."""

from dataclasses import replace

import pytest

from sds.checks.result import Answer
from sds.members_and_directives.house_rules import HOUSE_RULES
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.last_release import check_the_last_release, the_last_release
from sds.record.member_entries import MemberName
from sds.record.member_parts import HouseRuleSwitched
from sds.record.samples import NOON

MEMBER = MemberName(client="client-1", name="app-1")


def switched(rule=4, on=False, by=ActorKind.WARDEN):
    return HouseRuleSwitched(
        member=MEMBER,
        rule=rule,
        number=1,
        on=on,
        reason="the app is down by design",
        by=Actor(by, "someone"),
        at=NOON,
    )


@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize(
    "by", [each for each in ActorKind if each is not ActorKind.WARDEN], ids=lambda by: by.value
)
def test_rule_8_only_the_warden_switches_a_house_rule(by, on):
    with pytest.raises(ValueError, match="can't be by"):
        switched(by=by, on=on)


@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("rule", [*(each.number for each in HOUSE_RULES), 0, 8, True, "4"])
def test_rule_8_only_house_rules_4_and_5_are_ever_switched(rule, on):
    if rule in (4, 5):
        assert switched(rule, on).rule == rule
        return
    with pytest.raises(ValueError, match="house rule"):
        switched(rule, on)


def test_rule_8_one_path_switches_a_house_rule_and_one_changes_a_part():
    """The last release's check finds where a kind it doesn't read is made. Told that the last
    release reads no switch, it finds the one file that makes them, and so for a change to a
    directive or a version limit."""
    last = the_last_release()

    def without(kind):
        reads = {name: fields for name, fields in last.reads.items() if name != kind}
        return check_the_last_release(replace(last, reads=reads))

    for kind, file in (
        ("HouseRuleSwitched", "house_rule_switch"),
        ("DirectiveChanged", "part_change"),
        ("VersionLimitChanged", "part_change"),
    ):
        result = without(kind)
        assert result.answer is Answer.FAILED
        assert result.reason == (
            f"instance/web/{file}.py writes {kind}, which the last release doesn't read"
        )
