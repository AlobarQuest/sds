"""The runner's alerts for an exposed credential SDS can't rotate and for the client's own secrets'
ages: a telling is an alert only when the Warden is told; a client's secret past its age, and each
couldn't check, is an alert; and a notice is never stepped through the flow."""

from dataclasses import replace
from datetime import datetime

from sds.checks.result import Answer
from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert
from sds.intake.client_ages_lane import ClientAgeReport
from sds.intake.exposure_lane import ExposureReport
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Moved
from sds.orchestrator.exposures import Exposed, exposure_work
from sds.orchestrator.stages import Stage

WORK = exposure_work("client-made-up", "found at a made-up place")
SECRET = "made_up_secret"


class Fixed:
    def __init__(self, *reports):
        self.reports = reports

    def report(self, now):
        return self.reports


def sent_for(wired, clock, hub, *reports):
    Runner(replace(wired, reporters=(Fixed(*reports),)), clock).one_pass()
    return [alert for alert in hub.sent if alert["title"] in {a.title for a in RunnerAlert}]


def told(number, warden, member=None):
    return ExposureReport(work=WORK, secret=SECRET, member=member, number=number, warden=warden)


def test_a_telling_the_warden_is_told_of_is_an_alert_keyed_by_the_notice(wired, clock, hub):
    first, again = sent_for(wired, clock, hub, told(1, True), told(2, True, "member-1"))

    assert first["title"] == RunnerAlert.EXPOSED_CREDENTIAL.title
    assert first["key"] == again["key"]
    assert SECRET in first["message"] and "member-1" in again["message"]
    assert "made-up place" not in first["message"] + again["message"]


def test_a_telling_to_the_client_alone_is_no_alert(wired, clock, hub):
    assert sent_for(wired, clock, hub, told(1, False)) == []


def test_a_notice_that_couldnt_check_is_an_alert(wired, clock, hub):
    report = ExposureReport(
        work=WORK, secret=None, member=None, number=None, warden=True, reason="made-up reason"
    )
    [alert] = sent_for(wired, clock, hub, report)
    assert alert["title"] == RunnerAlert.REPORT_COULDNT_CHECK.title


def test_a_clients_secret_past_its_age_and_its_couldnt_check_are_alerts(wired, clock, hub):
    changed = datetime(2026, 1, 1, tzinfo=clock().tzinfo)
    old, unsure = sent_for(
        wired,
        clock,
        hub,
        ClientAgeReport(secret=SECRET, answer=Answer.PASSED, changed=clock()),
        ClientAgeReport(secret=SECRET, answer=Answer.FAILED, changed=changed),
        ClientAgeReport(secret=SECRET, answer=Answer.COULDNT_CHECK, reason="made-up reason"),
    )
    assert old["title"] == RunnerAlert.CLIENTS_SECRET_PAST_ITS_AGE.title
    assert unsure["title"] == RunnerAlert.REPORT_COULDNT_CHECK.title
    assert old["key"] == unsure["key"]
    assert SECRET in old["message"] and "made-up reason" in unsure["message"]


def test_a_notice_is_never_stepped_through_the_flow(wired, record, clock):
    record.add(
        Exposed(
            work=WORK,
            stage=Stage.INTAKE,
            round=1,
            by=Actor(ActorKind.MODULE, "the secret store module"),
            at=clock(),
            client="client-made-up",
            secret=SECRET,
            fact="found at a made-up place",
        )
    )
    Runner(replace(wired, reporters=()), clock).one_pass()

    assert [entry for entry in record.entries(WORK) if type(entry) is Moved] == []
