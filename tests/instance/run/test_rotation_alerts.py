"""The runner's alerts for house rule 2's lane: a secret not past its age, and a rotation reported,
are no alert; couldn't check and a refusal are each an alert keyed by the secret."""

from dataclasses import replace

from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert
from sds.intake.answers import Refusal, couldnt_check, refused, started
from sds.intake.rotation_lane import RotationReport
from tests.instance.run.conftest import named

SECRET = "made_up_secret"


class Fixed:
    def __init__(self, *reports):
        self.reports = reports

    def report(self, now):
        return self.reports


def sent_for(wired, clock, hub, *reports):
    Runner(replace(wired, reporters=named(Fixed(*reports))), clock).one_pass()
    return [alert for alert in hub.sent if alert["title"] in {a.title for a in RunnerAlert}]


def test_a_secret_within_its_age_or_reported_is_no_alert(wired, clock, hub):
    reports = (RotationReport(SECRET, None), RotationReport(SECRET, started("work-1")))

    assert sent_for(wired, clock, hub, *reports) == []


def test_couldnt_check_and_a_refusal_are_alerts_and_neither_hides_the_other(wired, clock, hub):
    unsure, refusal = sent_for(
        wired,
        clock,
        hub,
        RotationReport(SECRET, couldnt_check("its age: the made-up store failed")),
        RotationReport(SECRET, refused(Refusal.NOT_A_MEMBER)),
    )

    assert unsure["title"] == RunnerAlert.REPORT_COULDNT_CHECK.title
    assert refusal["title"] == RunnerAlert.REPORT_REFUSED.title
    assert unsure["key"] != refusal["key"]
    assert SECRET in unsure["message"] and "made-up store failed" in unsure["message"]


def test_works_that_cant_be_read_are_an_alert_that_names_no_secret(wired, clock, hub):
    [alert] = sent_for(
        wired, clock, hub, RotationReport(None, couldnt_check("the record can't be read of w"))
    )

    assert alert["title"] == RunnerAlert.REPORT_COULDNT_CHECK.title
    assert "the client's secrets: the record can't be read of w" in alert["message"]


def test_a_secret_past_its_age_is_one_alert_that_says_what_became_of_its_rotation(
    wired, clock, hub
):
    rotating, held = sent_for(
        wired,
        clock,
        hub,
        RotationReport(SECRET, started("work-1"), past=True),
        RotationReport("another_secret", couldnt_check("the stop is set"), past=True),
    )

    assert rotating["title"] == held["title"] == RunnerAlert.SECRET_PAST_ITS_AGE.title
    assert rotating["key"] != held["key"]
    assert SECRET in rotating["message"] and "Its rotation is open" in rotating["message"]
    assert "isn't rotating it: the stop is set" in held["message"]
