"""Rule 21, for the alerts themselves: one that couldn't be sent is tried again until alert-hub has
it, a condition that's still open is sent again only after the set time, and no alert hides
another."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.checks.result import Answer as CheckAnswer
from sds.instance.alarm import Answer, WorkAnswer
from sds.instance.alert_book import REFUSED_TITLE, AlertBook
from sds.instance.off_the_loop import Background, SenderOffTheLoop
from sds.instance.reporting import SaysWhereItLooked
from sds.instance.runner_alerts import RunnerAlert
from sds.instance.wiring import wire
from sds.intake.answers import couldnt_check
from sds.intake.backup_lane import BackupMissed, BackupReport
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send, SendAnswer
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from tests.instance.run.alerts.conftest import StepsRaise, titled
from tests.instance.run.conftest import CREDENTIAL, START, named
from tests.intake.npm.conftest import MEMBER as THE_MEMBER

MEMBER = MemberName.of(THE_MEMBER)
AGAIN_AFTER = 6 * 60 * 60
PAST = "Work past its time limit"
STEP_RAISED = RunnerAlert.STEP_RAISED.title


@pytest.fixture
def quiet(wired):
    """The instance with no reporter, so only the works raise anything."""
    return replace(wired, reporters=())


@pytest.fixture
def steps(quiet):
    """The instance whose steps raise while a test says so, and otherwise wait."""
    return replace(
        quiet, orchestrator=StepsRaise(quiet.orchestrator, Step(StepKind.WAITING, "made-up"))
    )


def past(hub):
    return [alert for alert in hub.sent if alert["title"].startswith(PAST)]


def make_late(wired, clock):
    clock.now += wired.orchestrator.limits.of(Stage.MAKE) * 2


def test_rule_21_an_alert_that_couldnt_be_sent_is_tried_again_though_its_raised_only_once(
    steps, arrived, passes, hub
):
    arrived("work-a", Stage.MAKE)
    loop = passes(steps)
    hub.raises = OSError("made-up")
    loop.run()
    steps.orchestrator.raising = False
    loop.run()
    hub.raises = None
    hub.sent.clear()

    loop.run(3)

    assert len(titled(hub, STEP_RAISED)) == 1


def test_rule_21_an_open_condition_whose_alert_wasnt_sent_is_sent_by_the_next_runner(
    quiet, settings, outside, clock, arrived, passes, hub
):
    arrived("work-a", Stage.MAKE)
    make_late(quiet, clock)
    hub.raises = OSError("made-up")
    loop = passes(quiet)
    loop.run()
    hub.raises = None
    hub.sent.clear()

    started_again = wire(settings, outside, clock=clock, credential=CREDENTIAL)
    loop.restart(replace(started_again, reporters=()))
    loop.run()

    assert len(past(hub)) == 1


def test_rule_21_an_open_condition_is_sent_again_only_after_the_set_time(
    quiet, clock, arrived, passes, hub
):
    arrived("work-a", Stage.MAKE)
    make_late(quiet, clock)
    loop = passes(quiet)
    loop.run(3)
    assert len(past(hub)) == 1

    clock.later(AGAIN_AFTER - 1)
    loop.run()
    assert len(past(hub)) == 1

    clock.later(1)
    loop.run(2)
    first, again = past(hub)
    assert first == again


def test_rule_21_a_condition_that_closed_and_opened_again_is_sent_at_once(
    steps, arrived, passes, hub
):
    arrived("work-a", Stage.MAKE)
    loop = passes(steps)
    loop.run()
    steps.orchestrator.raising = False
    loop.run()
    steps.orchestrator.raising = True
    loop.run()

    assert len(titled(hub, STEP_RAISED)) == 2


def test_rule_21_two_works_past_their_limit_are_two_alerts(quiet, clock, arrived, passes, hub):
    arrived("work-a", Stage.MAKE)
    arrived("work-b", Stage.MAKE)
    make_late(quiet, clock)

    passes(quiet).run()

    first, second = past(hub)
    assert "work-a" in first["title"] + second["title"]
    assert "work-b" in first["title"] + second["title"]
    assert first["key"] != second["key"]


def test_rule_21_the_alarms_own_couldnt_check_is_alerted(quiet, arrived, passes, hub):
    class CantCheck:
        def run(self, now, works, steps):
            return tuple(
                WorkAnswer(work, Answer.COULDNT_CHECK, reason="made-up reason") for work in works
            )

    arrived("work-a", Stage.MAKE)

    passes(replace(quiet, alarm=CantCheck())).run(2)

    [alert] = titled(hub, "An instance's work alarm couldn't check a work")
    assert "work-a" in alert["message"] and "made-up reason" in alert["message"]


def test_rule_21_each_lane_that_raises_is_alerted_and_named(wired, record, passes, hub):
    """Three lanes read the list of works, which raises here."""

    def cant_be_listed():
        raise OSError("made-up")

    record.works = cant_be_listed

    passes(wired).run()

    alerts = titled(hub, RunnerAlert.REPORTER_RAISED.title)
    said = " ".join(alert["message"] for alert in alerts)
    assert len({alert["key"] for alert in alerts}) == len(alerts) == 3
    for lane in ("rotation lane", "exposed credentials'", "exposed secrets' rotations'"):
        assert lane in said


def test_rule_21_the_stops_time_doesnt_close_what_a_step_cant_say(
    quiet, clock, stop, arrived, passes, hub
):
    """Under the stop a step says only that it's held, so what it said before is still open."""

    class Waits(StepsRaise):
        def step(self, work, now):
            return Step(StepKind.HELD, "made-up") if self.raising else self.gives

    arrived("work-a", Stage.DECIDE)
    refused = Waits(quiet.orchestrator, Step(StepKind.REFUSED, "made-up"))
    refused.raising = False
    loop = passes(replace(quiet, orchestrator=refused))
    loop.run()
    refused.raising = True
    loop.run()
    refused.raising = False
    loop.run()

    sent = [alert for alert in hub.sent if alert["title"].startswith("Work refused")]
    assert len(sent) == 1


class GivesInTurn:
    """A lane that gives each of `runs` in turn: its reports, and where it looked whole."""

    def __init__(self, *runs):
        self.runs = list(runs)
        self.looked = set()

    def report(self, now):
        reports, self.looked = self.runs.pop(0)
        return reports


UNREAD = BackupReport(MEMBER, couldnt_check("made-up"))
MISSED = BackupMissed(MEMBER, START)


@pytest.mark.parametrize(
    ("between", "times"),
    [(((), set()), 1), (((), {None}), 1), (((), {None, MEMBER}), 2)],
    ids=["not due", "the member not looked at", "the member looked at, and well"],
)
def test_rule_21_a_lanes_condition_closes_only_when_a_run_looked_and_found_it_gone(
    wired, passes, hub, between, times
):
    found = ((MISSED,), {None, MEMBER})
    lane = SaysWhereItLooked(GivesInTurn(found, between, found))

    passes(replace(wired, reporters=named(lane))).run(3)

    assert len(titled(hub, RunnerAlert.BACKUP_MISSED.title)) == times


def test_rule_21_a_report_that_couldnt_check_doesnt_hide_the_missed_backup(wired, passes, hub):
    lane = SaysWhereItLooked(GivesInTurn(((UNREAD,), {None}), ((MISSED,), {None, MEMBER})))

    passes(replace(wired, reporters=named(lane))).run(2)

    [unread] = titled(hub, RunnerAlert.REPORT_COULDNT_CHECK.title)
    [missed] = titled(hub, RunnerAlert.BACKUP_MISSED.title)
    assert unread["key"] != missed["key"]


def test_rule_21_a_condition_that_closed_and_opened_again_in_one_pass_is_sent_at_once(
    quiet, arrived, passes, hub
):
    class InTurn(StepsRaise):
        kinds = (StepKind.REFUSED, StepKind.RAN, StepKind.REFUSED, StepKind.REFUSED)

        def step(self, work, now):
            kind, *self.kinds = self.kinds
            return Step(kind, "made-up")

    arrived("work-a", Stage.MAKE)

    passes(replace(quiet, orchestrator=InTurn(quiet.orchestrator, None))).run(3)

    sent = [alert for alert in hub.sent if alert["title"].startswith("Work refused")]
    assert [alert["status"] for alert in sent] == ["firing", "resolved", "firing"]


class RefusesAsWritten:
    """Refuses each alert but one in the book's fixed words."""

    def __init__(self):
        self.sent = []

    def send(self, alert):
        self.sent.append(alert)
        if alert.title == REFUSED_TITLE:
            return SendAnswer(Send.SENT, outcome="created")
        return SendAnswer(Send.REFUSED, reason="made-up")


@pytest.mark.parametrize("times", [0, 1, 2], ids=["raised once", "open", "raised twice a pass"])
def test_rule_21_an_alert_refused_after_the_grace_goes_once_in_fixed_words(clock, times):
    """Each answer comes only between passes. `times` is how often each later pass raises it."""
    waiting = []
    refuses = RefusesAsWritten()
    off = SenderOffTheLoop(refuses, Background(start=waiting.append, grace=0))
    book = AlertBook(off, clock, timedelta(seconds=AGAIN_AFTER))
    alert = Alert(key="k", severity="critical", status="firing", title="t", message="m")

    book.send(alert)
    for _ in range(5):
        book.end_of_pass()
        while waiting:
            waiting.pop(0)()
        for _ in range(times):
            book.send(alert)

    first, instead = refuses.sent
    assert first == alert
    assert (instead.key, instead.title) == ("k", REFUSED_TITLE)
    assert book.path().answer is CheckAnswer.PASSED
