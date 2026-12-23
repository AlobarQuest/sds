"""The message of the alert that raises work stuck on the rollback (D-162): while SDS doesn't know
the app is back on the commit before the merge, it says plainly what SDS knows the app runs, in
SDS's own words. The messages are written out here, so a test doesn't read them from the code it
checks."""

from datetime import timedelta

import pytest

from sds.instance.alarm import Alarm, Answer, Condition
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from tests.instance.conftest import HELD_EVERY
from tests.orchestrator.watch_and_report.conftest import COMMIT, OTHER, Watching
from tests.orchestrator.watch_and_report.stuck.conftest import (
    AFTER_THE_HOLD,
    OUTSIDE,
    retry,
    stuck_on_the,
)
from tests.watch_and_report.conftest import BASE, DEPLOY_REFUSED

FAILED_RELEASE = "; the app is still running the failed release"
UNCHECKED = (
    "; SDS couldn't check which commit the app runs, so it may still be running the failed release"
)
ANOTHER = (
    "; the app reports another commit, neither the failed release's nor the one before the merge"
)
UNREAD = [None] * TRIES
# What the app reports before the rollback's deploy, what it reports after it, and what the alert
# says. With nothing after it, the work is stuck before the deploy.
READS = {
    "another commit before the deploy": ([OTHER], [], ANOTHER),
    "couldn't check before the deploy": (UNREAD, [], UNCHECKED),
    "couldn't check after the deploy": ([COMMIT], UNREAD, UNCHECKED),
    "the failed release after the deploy": ([COMMIT], [COMMIT], FAILED_RELEASE),
    "another commit after the deploy": ([COMMIT], [OTHER], ANOTHER),
}


@pytest.fixture
def message(sender, setup, hub):
    """The message of the one alert the alarm sends for stuck work, from the conveyor's step."""

    def sent(watching):
        flow = watching.flow
        step = flow.step()
        assert step.kind is StepKind.STUCK
        alarm = Alarm(flow.orchestrator, sender, setup, HELD_EVERY)
        answers = alarm.run(watching.arrival(), [flow.work], {flow.work: step})
        assert [(answer.answer, answer.condition) for answer in answers] == [
            (Answer.ALERTED, Condition.STUCK)
        ]
        return hub.sent[-1]["message"]

    return sent


def names_the_call(watching, name):
    return (
        f"{watching.flow.work} is stuck at Watch and report; why is in the record, in the reply to "
        f"the call {name}"
    )


def test_a_refused_deploys_alert_says_the_app_is_still_running_the_failed_release(message):
    watching, name = stuck_on_the("deploy")

    assert message(watching) == names_the_call(watching, name) + FAILED_RELEASE


@pytest.mark.parametrize(("before", "after", "says"), READS.values(), ids=READS.keys())
def test_a_read_that_doesnt_show_the_app_back_says_what_sds_knows(message, before, after, says):
    watching = Watching(deployed=True).fails_and_goes_back()
    watching.reads = [COMMIT, *before]
    step = watching.run()
    if after:
        # The read after the deploy is asked and has no reply yet; it comes past the time limit.
        assert step.kind is not StepKind.STUCK
        watching.flow.now += watching.flow.limits.of(Stage.WATCH_AND_REPORT) + timedelta(seconds=1)
        watching.reads = [*after]
        assert watching.run().kind is StepKind.STUCK

    said = message(watching)

    assert said.startswith(f"{watching.flow.work} is stuck at Watch and report; ")
    assert said.endswith(says)
    assert not [each for each in (*OUTSIDE, COMMIT, OTHER, BASE) if each in said]


def test_after_the_wardens_retry_the_alert_says_what_the_latest_reply_does(message):
    watching, _ = stuck_on_the("another commit")
    assert message(watching).endswith(ANOTHER)
    retry(watching)
    watching.reads = [COMMIT]
    watching.deploys = [DEPLOY_REFUSED]
    assert watching.run().kind is StepKind.STUCK

    assert message(watching).endswith(FAILED_RELEASE)


@pytest.mark.parametrize("way", AFTER_THE_HOLD)
def test_once_the_app_is_back_the_alert_never_says_the_failed_release_may_run(message, way):
    watching, name = stuck_on_the(way)

    assert message(watching) == names_the_call(watching, name)
