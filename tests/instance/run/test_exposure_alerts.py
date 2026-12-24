"""The runner's alerts for an exposed credential SDS can't rotate and for the client's own secrets'
ages: the wired lane raises a telling to the Warden before it keeps it, and keeps none it couldn't
send; a client's secret past its age, and each couldn't check, is an alert; and a notice is never
stepped through the flow."""

from dataclasses import replace
from datetime import datetime

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import ALERT_HUB_TOKEN, LANDLORD_CREDENTIAL
from sds.instance.alert_keys import exposure_key
from sds.instance.reporting import Looked
from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert, raise_exposure
from sds.intake.client_ages_lane import ClientAgeReport
from sds.intake.exposure_lane import ExposureReport
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Moved
from sds.orchestrator.exposures import Exposed, ToldOfExposure, exposure_work
from sds.orchestrator.stages import Stage
from tests.instance.run.conftest import named

WORK = exposure_work("client-made-up", "found at a made-up place")
SECRET = "made_up_secret"


class Fixed:
    def __init__(self, *reports):
        self.reports = reports

    def report(self, now):
        return self.reports


def sent_for(wired, clock, hub, *reports):
    Runner(replace(wired, reporters=named(Fixed(*reports))), clock).one_pass()
    return [alert for alert in hub.sent if alert["title"] in {a.title for a in RunnerAlert}]


def told(number, warden, member=None):
    return ExposureReport(work=WORK, secret=SECRET, member=member, number=number, warden=warden)


def exposed(record, clock, secret=SECRET):
    record.add(
        Exposed(
            work=WORK,
            stage=Stage.INTAKE,
            round=1,
            by=Actor(ActorKind.MODULE, "the secret store module"),
            at=clock(),
            client="client-made-up",
            secret=secret,
            fact="found at a made-up place",
        )
    )


def tellings(record):
    return [entry for entry in record.entries(WORK) if type(entry) is ToldOfExposure]


def test_a_telling_raised_to_the_warden_is_keyed_by_its_notice_and_its_number(sender, hub):
    for report in (told(1, True), told(2, True, "member-1")):
        assert raise_exposure(sender, "instance-made-up", report) is True

    first, again = hub.sent
    assert first["title"] == RunnerAlert.EXPOSED_CREDENTIAL.title
    assert first["key"] == exposure_key("instance-made-up", WORK)
    assert again["key"] == f"{first['key']}:r1"
    assert SECRET in first["message"] and "member-1" in again["message"]
    assert "made-up place" not in first["message"] + again["message"]


def test_the_wired_lane_raises_a_notice_to_the_warden_and_keeps_its_telling(
    wired, record, clock, hub
):
    exposed(record, clock)
    Runner(wired, clock).one_pass()

    titles = [alert["title"] for alert in hub.sent]
    assert titles.count(RunnerAlert.EXPOSED_CREDENTIAL.title) == 1
    assert [each.number for each in tellings(record)] == [1]


def test_an_alert_the_hub_doesnt_take_keeps_no_telling(wired, record, clock, hub):
    exposed(record, clock)
    hub.raises = OSError("made-up refusal")
    Runner(wired, clock).one_pass()

    assert tellings(record) == []
    assert RunnerAlert.REPORT_COULDNT_CHECK.title in [alert["title"] for alert in hub.sent]


def test_a_telling_reported_to_the_runner_is_only_logged(wired, clock, hub):
    assert sent_for(wired, clock, hub, told(1, True), told(2, False)) == []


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
    assert old["key"] != unsure["key"]
    assert SECRET in old["message"] and "made-up reason" in unsure["message"]


def test_a_secret_only_the_warden_rotates_says_so_in_each_alert(wired, clock, hub, sender):
    old = ClientAgeReport(secret=ALERT_HUB_TOKEN, answer=Answer.FAILED, changed=clock())
    [aged] = sent_for(wired, clock, hub, old)
    report = replace(told(1, True), secret=LANDLORD_CREDENTIAL)
    assert raise_exposure(sender, "instance-made-up", report) is True

    assert aged["title"] == RunnerAlert.WARDENS_SECRET_PAST_ITS_AGE.title
    assert RunnerAlert.WARDENS_SECRET_PAST_ITS_AGE.severity == "critical"
    assert ". Only the Warden can rotate it" in aged["message"]
    assert "only the Warden can rotate it" in hub.sent[-1]["message"]


def test_a_notice_is_never_stepped_through_the_flow(wired, record, clock):
    exposed(record, clock)
    Runner(replace(wired, reporters=()), clock).one_pass()

    assert [entry for entry in record.entries(WORK) if type(entry) is Moved] == []


def test_a_run_the_stop_cut_short_closes_no_alert_of_a_notice_it_never_reached(wired, clock, hub):
    def unread(work):
        return ExposureReport(
            work=work, secret=None, member=None, number=None, warden=True, reason="made-up"
        )

    first, second = unread(WORK), unread(f"{WORK}-2")
    whole, cut = (first, second, Looked(None)), (first,)
    lane = Fixed(*whole)
    runner = Runner(replace(wired, reporters=named(lane)), clock)
    for lane.reports in (whole, cut, whole):
        runner.one_pass()

    sent = [alert["key"] for alert in hub.sent]
    assert (len(sent), len(set(sent))) == (2, 2)
