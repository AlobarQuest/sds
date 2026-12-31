"""House rule 1: an exposed secret SDS makes is replaced at once. The Warden's report of the
record's password has it rotated, and one made while the Warden's stop is set waits for it."""

from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from sds.instance.instance_secrets import client_of
from sds.instance.runner import Runner
from sds.intake.exposure_report import ExposureReported, Response, report_an_exposure
from sds.orchestrator.entries import Called
from sds.orchestrator.stop import Switch


def reported(settings, outside, clock):
    client = client_of(settings)
    report = ExposureReported(
        client=client.name,
        secret=RECORD_PASSWORD,
        member=None,
        by="a made-up Warden",
        at=clock(),
    )
    return report_an_exposure(outside.record, client, outside.members, report)


def test_house_rule_1_the_reported_password_is_rotated(
    wired_with, run, rotated, settings, outside, clock
):
    assert reported(settings, outside, clock).response is Response.ROTATION

    work, finished = run(wired_with())
    assert finished
    rotated(work)


def test_house_rule_1_a_report_under_the_stop_is_told_and_is_rotated_once_its_clear(
    wired_with, run, rotated, settings, outside, clock, stop, role, record, hub
):
    stop.switch = Switch.STOPPED
    work = reported(settings, outside, clock).answer.work
    wired = wired_with()

    Runner(wired, clock).one_pass()
    assert role.asked == [] and not [e for e in record.entries(work) if type(e) is Called]
    assert any(RECORD_PASSWORD in alert["message"] for alert in hub.sent)

    stop.switch = Switch.CLEAR
    assert run(wired) == (work, True)
    rotated(work)
