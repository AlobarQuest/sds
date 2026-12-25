"""While Update is off for a member, its dependencies aren't read, so none of its npm alerts end.
They end at the first look, once Update is on again, that finds the dependency fine."""

import pytest

from sds.instance.alert_keys import not_stored_key, report_key, vulnerability_key
from sds.intake.answers import Taken
from sds.intake.npm_updates import NpmReporter
from sds.members_and_directives.feature_in_force import FeatureInForce, FeatureIs
from sds.members_and_directives.people import Member, Portfolio
from sds.record.member_entries import MemberName
from tests.instance.run.conftest import unwrapped
from tests.instance.run.known_vulnerabilities.conftest import EVERY, vulnerable
from tests.instance.run.known_vulnerabilities.test_told import MEMBER
from tests.intake.npm.conftest import CLIENT
from tests.intake.npm.conftest import MEMBER as THE_MEMBER

SECOND = Member(name="member-b", client=CLIENT)
OTHER = MemberName.of(SECOND)
DEEP = ("deep", "0.1.0")


@pytest.fixture
def off(looks, dependencies):
    """The members whose Update is off, beside one more npm member."""
    members = set()
    dependencies.members.append(OTHER)
    lane = unwrapped(looks.reporters[0])
    assert isinstance(lane, NpmReporter)
    lane.members = lambda: Portfolio(CLIENT, [THE_MEMBER, SECOND])
    dependencies.update = lambda member: FeatureInForce(
        FeatureIs.OFF if member in members else FeatureIs.ON
    )
    return members


@pytest.fixture
def statuses(looks, hub):
    """The statuses sent of a member's vulnerability alert, and of its couldn't check."""

    def sent(member):
        keys = (
            vulnerability_key(looks.instance, member, *DEEP),
            not_stored_key(report_key(looks.instance, member, None), Taken.COULDNT_CHECK),
        )
        return [[each["status"] for each in hub.sent if each["key"] == key] for key in keys]

    return sent


def test_no_npm_alert_of_a_member_ends_while_its_update_is_off(
    looks, passes, clock, npm, dependencies, off, statuses
):
    loop = passes(looks)
    npm.found = {"deep": vulnerable()}
    dependencies.nested = [DEEP]
    dependencies.others = {"unread": frozenset({"odd"})}
    loop.run()
    assert statuses(MEMBER) == statuses(OTHER) == [["firing"], ["firing"]]

    off.add(MEMBER)
    npm.found, dependencies.others = {}, {}
    for _ in range(2):
        clock.later(EVERY)
        loop.run()
        assert statuses(MEMBER) == [["firing"], ["firing"]]
        assert statuses(OTHER) == [["firing", "resolved"], ["firing", "resolved"]]

    off.clear()
    clock.later(EVERY)
    loop.run()
    assert statuses(MEMBER) == [["firing", "resolved"], ["firing", "resolved"]]
