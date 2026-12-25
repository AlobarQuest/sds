"""How the runner's alerts end: one whose condition is over is resolved, what couldn't be checked
resolves nothing, and one for something that happened once stays open for a person to close."""

from dataclasses import replace
from datetime import datetime

import pytest

from sds.checks.result import Answer as CheckAnswer
from sds.instance.alarm import Answer, Condition, WorkAnswer
from sds.instance.alert_keys import WorkAlerts
from sds.instance.record_backup_lane import Night, RecordBackupReport
from sds.instance.reporting import SaysWhereItLooked
from sds.intake.answers import Refusal, couldnt_check, refused, started
from sds.intake.backup_lane import BackupReport
from sds.intake.client_ages_lane import ClientAgeReport
from sds.intake.restart_lane import RestartReport
from sds.intake.rotation_lane import RotationReport
from sds.modules.alert_hub.alert import Alert
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.stages import Stage
from tests.instance.run.alerts.conftest import StepsRaise
from tests.instance.run.alerts.test_rule_21 import MEMBER, MISSED, GivesInTurn
from tests.instance.run.conftest import START, named

SECRET = "made_up_secret"
UNSURE = couldnt_check("made-up")
CHANGED = datetime(2025, 1, 1, tzinfo=START.tzinfo)


def age(answer):
    changed = None if answer is CheckAnswer.COULDNT_CHECK else CHANGED
    return ClientAgeReport(secret=SECRET, answer=answer, changed=changed, reason="made-up")


# Each: what a lane raises, a later run that couldn't check, and one that finds it over.
LANES = {
    "a missed backup": (MISSED, BackupReport(MEMBER, UNSURE), None),
    "restarts past their limit": (
        RestartReport(MEMBER, None),
        RestartReport(MEMBER, UNSURE),
        None,
    ),
    "a refused backup": (
        BackupReport(MEMBER, refused(Refusal.NOT_A_MEMBER)),
        BackupReport(None, UNSURE),
        None,
    ),
    "a secret SDS rotates past its age": (
        RotationReport(SECRET, started("work-1"), past=True),
        RotationReport(SECRET, UNSURE),
        RotationReport(SECRET, None),
    ),
    "a secret whose age isn't known": (
        RotationReport(SECRET, started("work-1"), past=True),
        RotationReport(SECRET, started("work-2")),
        RotationReport(SECRET, None),
    ),
    "a secret's age while a work may be any secret's": (
        RotationReport(SECRET, started("work-1"), past=True),
        (RotationReport(SECRET, None), RotationReport(None, UNSURE)),
        RotationReport(SECRET, None),
    ),
    "a client's secret past its age": (
        age(CheckAnswer.FAILED),
        age(CheckAnswer.COULDNT_CHECK),
        age(CheckAnswer.PASSED),
    ),
    "the record's refused backup": (
        RecordBackupReport(Night.REFUSED, "made-up"),
        RecordBackupReport(Night.COULDNT_CHECK, "made-up"),
        RecordBackupReport(Night.GOOD),
    ),
}


def run_of(reports):
    """One run's reports, which looked at the member whole."""
    if reports is None:
        reports = ()
    return (reports if isinstance(reports, tuple) else (reports,)), {None, MEMBER}


@pytest.mark.parametrize("name", LANES)
def test_a_lanes_alert_is_resolved_once_its_over_and_never_by_what_couldnt_be_checked(
    wired, passes, hub, name
):
    raised, unsure, over = LANES[name]
    lane = SaysWhereItLooked(GivesInTurn(run_of(raised), run_of(unsure), run_of(over)))
    loop = passes(replace(wired, reporters=named(lane)))
    loop.run()
    key = hub.sent[0]["key"]

    def statuses():
        return [alert["status"] for alert in hub.sent if alert["key"] == key]

    loop.run()
    assert statuses() == ["firing"]
    loop.run()
    assert statuses() == ["firing", "resolved"]


class GivesSteps(StepsRaise):
    """Gives each of `kinds` in turn as the work's step in a pass."""

    def __init__(self, orchestrator, *kinds):
        super().__init__(orchestrator, None)
        self.kinds = list(kinds)

    def step(self, work, now):
        return Step(self.kinds.pop(0), "made-up")


class Raises:
    """The alarm: raises each of `rounds` in turn, a condition with its count, through the book."""

    def __init__(self, sender, *rounds):
        self.sender = sender
        self.rounds = list(rounds)

    def run(self, now, works, steps):
        condition, count = self.rounds.pop(0)
        [work] = works
        if condition is None:
            return (WorkAnswer(work, Answer.NOTHING_TO_RAISE),)
        key = WorkAlerts("instance-a").key(work, condition, count)
        self.sender.send(Alert(key, "warning", "firing", condition.value, "made-up"))
        return (WorkAnswer(work, Answer.ALERTED, condition, key),)


@pytest.fixture
def ran(wired, arrived, passes, hub):
    """The sent alerts' titles and statuses, but for the path's check, after a pass for each step
    kind, condition, and count given."""

    def run(*given):
        arrived("work-a", Stage.MAKE)
        steps = GivesSteps(wired.orchestrator, *(kind for kind, _, _ in given))
        alarm = Raises(wired.sender, *((condition, count) for _, condition, count in given))
        loop = passes(replace(wired, reporters=(), orchestrator=steps, alarm=alarm))
        loop.run(len(given))
        return [
            (alert["key"].partition(":work:")[2].partition(":")[2], alert["status"])
            for alert in hub.sent
            if ":work:" in alert["key"]
        ]

    return run


def test_a_stuck_work_that_goes_on_resolves_its_alert_but_not_under_the_wardens_stop(ran):
    sent = ran(
        (StepKind.STUCK, Condition.STUCK, None),
        (StepKind.HELD, None, None),
        (StepKind.STUCK, Condition.STUCK, None),
        (StepKind.WAITING, None, None),
        (StepKind.WAITING, None, None),
    )
    assert sent == [("stuck", "firing"), ("stuck", "resolved")]


def test_a_held_changes_alerts_are_all_resolved_only_once_the_hold_ends(ran):
    held = (
        (StepKind.CHANGE_HELD, Condition.HELD, 0),
        (StepKind.CHANGE_HELD, Condition.HELD, 1),
        (StepKind.CHANGE_HELD, Condition.HELD, 1),
    )
    sent = ran(*held, (StepKind.WAITING, None, None))
    assert sent[:2] == [("held", "firing"), ("held:r1", "firing")]
    assert sorted(sent[2:]) == [("held", "resolved"), ("held:r1", "resolved")]


def test_an_expired_versions_alert_stays_open_once_its_work_ended(ran):
    sent = ran(
        (StepKind.EXPIRED, Condition.EXPIRED, None),
        (StepKind.CANCELLED, None, None),
    )
    assert sent == [("expired", "firing")]
