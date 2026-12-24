"""Rule 21, for a known vulnerability SDS doesn't fix: it's told again only after the alert
book's set time, a look that couldn't check clears nothing, and one that's gone is told as new when
it's back."""

from datetime import timedelta

import pytest

from sds.instance.alert_book import AlertBook
from sds.instance.runner_alerts import RunnerAlert
from tests.instance.run.alerts.conftest import titled
from tests.instance.run.known_vulnerabilities.conftest import EVERY, vulnerable

TITLE = RunnerAlert.KNOWN_VULNERABILITY.title
COULDNT_CHECK = RunnerAlert.REPORT_COULDNT_CHECK.title


@pytest.fixture
def loop(looks, passes, npm, dependencies):
    """The runner after its first look found one nested vulnerability. A look is made each `EVERY`,
    and an open alert is told again only once three times that has passed."""
    assert type(looks.sender) is AlertBook
    looks.sender.every = timedelta(seconds=3 * EVERY)
    dependencies.nested = [("deep", "0.1.0")]
    npm.found = {"deep": vulnerable()}
    runs = passes(looks)
    runs.run()
    return runs


def test_rule_21_a_second_look_tells_nothing_before_the_time_and_the_same_alert_after(
    loop, clock, hub
):
    for _ in range(2):
        clock.later(EVERY)
        loop.run()
        assert len(titled(hub, TITLE)) == 1

    clock.later(EVERY)
    loop.run()
    first, again = titled(hub, TITLE)
    assert first == again


def test_rule_21_a_direct_one_with_no_fix_is_told_once_before_the_time_and_starts_one_work(
    looks, passes, clock, hub, npm, record
):
    looks.sender.every = timedelta(seconds=3 * EVERY)
    npm.found = {"left-pad": vulnerable("critical")}
    npm.published = {"left-pad": ["1.3.0"]}
    runs = passes(looks)
    runs.run()
    clock.later(EVERY)
    runs.run()
    assert len(titled(hub, TITLE)) == 1
    assert len(record.works()) == 1


def test_rule_21_one_that_a_whole_look_no_longer_finds_is_told_at_once_when_its_back(
    loop, clock, hub, npm
):
    npm.found, found = {}, npm.found
    clock.later(EVERY)
    loop.run()
    assert len(titled(hub, TITLE)) == 1

    npm.found = found
    clock.later(EVERY)
    loop.run()
    assert len(titled(hub, TITLE)) == 2


def test_rule_21_a_failed_batch_is_told_as_couldnt_check_and_clears_no_alert(loop, clock, hub, npm):
    npm.fails = True
    clock.later(EVERY)
    loop.run()
    unchecked = [alert["message"] for alert in titled(hub, COULDNT_CHECK)]
    assert any("deep" in message for message in unchecked)

    # Still open, so found again before its time, it isn't told as new.
    npm.fails = False
    clock.later(EVERY)
    loop.run()
    assert len(titled(hub, TITLE)) == 1
