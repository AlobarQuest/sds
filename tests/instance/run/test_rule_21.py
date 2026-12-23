"""Rule 21, the runner's part: work never waits silently. A pass that raises is logged and raised as
an alert, and the loop goes on; a step that raises is an alert for its work, and the other works
go on; a reporter's couldn't check is an alert, and starts nothing."""

import threading
from dataclasses import replace

from structlog.testing import capture_logs

from sds.instance.runner import Runner
from sds.orchestrator.conveyor import StageRaisedError
from sds.orchestrator.entries import Moved, Proposed
from sds.orchestrator.says_why import SaysWhyError
from sds.orchestrator.stages import Stage
from sds.record.record_backups import RecordBackedUp
from sds.release.stage import NOTHING_MADE, NotReleasableError
from sds.verify.stage import CouldntCheckError
from tests.instance.conftest import INSTANCE
from tests.instance.run.conftest import named


def test_rule_21_a_pass_that_raises_is_logged_and_alerted_and_the_loop_goes_on(
    wired, record, clock, hub
):
    record.raises = OSError("zz-database-said")
    passes = []
    runner = Runner(wired, clock, wait=lambda seconds: passes.append(seconds) or len(passes) > 1)
    with capture_logs() as logs:
        runner.run(threading.Event())
    failed = [log for log in logs if log["event"] == "a pass raised"]
    assert len(failed) == 2
    assert failed[0]["error"] == "OSError"
    assert "zz-database-said" not in str(logs)
    titles = [alert["title"] for alert in hub.sent]
    # The condition is still open at the second pass, so its alert isn't sent again.
    assert titles.count("An instance's pass raised") == 1
    assert "zz-database-said" not in str(hub.sent)


def test_rule_21_a_step_that_raises_is_alerted_and_the_other_works_go_on(wired, record, clock, hub):
    # Work at Intake with no first entry from a door: Intake's stage raises for it.
    record.add(Moved(work="work-broken", stage=Stage.INTAKE, round=1, by=INSTANCE, at=clock()))
    with capture_logs() as logs:
        Runner(wired, clock).one_pass()
    [raised] = [log for log in logs if log["event"] == "a step raised"]
    assert (raised["work"], raised["error"]) == ("work-broken", "StageRaisedError")
    [alert] = [alert for alert in hub.sent if alert["title"] == "An instance's step raised"]
    assert "work-broken" in alert["message"]
    assert Proposed in [type(entry) for entry in record.kept]


def test_rule_21_a_reporters_couldnt_check_is_alerted_and_starts_nothing(
    wired, record, clock, hub, dependencies
):
    dependencies.raises = OSError("zz-github-said")
    with capture_logs() as logs:
        Runner(wired, clock).one_pass()
    assert [type(entry) for entry in record.kept] == [RecordBackedUp]
    [alert] = hub.sent
    assert alert["title"] == "A report couldn't check"
    assert "member-a" in alert["message"]
    assert "OSError" in alert["message"]
    assert "zz-github-said" not in str(hub.sent) + str(logs)


def test_rule_21_a_report_raised_again_sends_the_same_alert(wired, clock, hub, dependencies):
    dependencies.raises = OSError("zz")
    runner = Runner(wired, clock)
    runner.one_pass()
    clock.later(6 * 60 * 60)
    runner.one_pass()
    # House rule 4's lane alerts too by then: the made-up footprint can't be read.
    first, again = [alert for alert in hub.sent if "npm report" in alert["message"]]
    assert first["key"] == again["key"]


def test_rule_21_a_reporter_that_raises_is_alerted_and_the_works_are_still_stepped(
    wired, record, clock, hub, outside
):
    record.add(Moved(work="work-broken", stage=Stage.INTAKE, round=1, by=INSTANCE, at=clock()))

    class Raising:
        def report(self, now):
            raise OSError("zz-reporter-said")

    runner = Runner(replace(wired, reporters=named(Raising())), clock)
    with capture_logs() as logs:
        runner.one_pass()
    [raised] = [log for log in logs if log["event"] == "a reporter raised"]
    assert raised["error"] == "OSError"
    titles = [alert["title"] for alert in hub.sent]
    assert "An instance's reporter raised" in titles
    assert "An instance's step raised" in titles
    assert "a pass ran" in [log["event"] for log in logs]


def test_rule_21_a_work_that_cant_be_read_is_alerted_and_the_alarm_still_runs(
    wired, record, clock, hub
):
    runner = Runner(wired, clock)
    runner.one_pass()
    clock.later(6 * 60 * 60)
    record.add(Moved(work="work-unreadable", stage=Stage.INTAKE, round=1, by=INSTANCE, at=clock()))
    readable = record.entries

    def entries(work):
        if work == "work-unreadable":
            raise OSError("zz-database-said")
        return readable(work)

    record.entries = entries
    hub.sent.clear()
    with capture_logs() as logs:
        runner.one_pass()
    titles = [alert["title"] for alert in hub.sent]
    assert "An instance couldn't read a work" in titles
    # The other work is raised again, once the set time has passed.
    assert any(title.startswith("Work ") for title in titles)
    assert "a pass raised" not in [log["event"] for log in logs]


def test_rule_21_a_step_that_raises_for_a_reason_names_it_and_not_its_text(
    wired, record, clock, hub
):
    record.add(Moved(work="work-verify", stage=Stage.INTAKE, round=1, by=INSTANCE, at=clock()))

    class Raising:
        def __init__(self, orchestrator):
            self.record = orchestrator.record

        def step(self, work, now):
            try:
                raise CouldntCheckError(work, "zz-text-of-the-error", ("a check isn't completed",))
            except CouldntCheckError as error:
                raise StageRaisedError(f"{work}: Verify raised") from error

    runner = Runner(replace(wired, orchestrator=Raising(wired.orchestrator)), clock)
    with capture_logs() as logs:
        runner.one_pass()
    [raised] = [log for log in logs if log.get("work") == "work-verify"]
    assert raised["why"] == ["a check isn't completed"]
    [alert] = [alert for alert in hub.sent if "work-verify" in alert["message"]]
    assert alert["message"] == (
        "A step of work-verify raised StageRaisedError; a check isn't completed."
    )
    assert "zz-text-of-the-error" not in str(hub.sent) + str(logs)


def test_rule_21_a_stages_own_error_reaches_the_alert_with_its_reason_not_only_its_class(
    wired, record, clock, hub
):
    record.add(Moved(work="work-release", stage=Stage.INTAKE, round=1, by=INSTANCE, at=clock()))

    class Raising:
        def __init__(self, orchestrator):
            self.record = orchestrator.record

        def step(self, work, now):
            try:
                raise NotReleasableError(work, NOTHING_MADE)
            except NotReleasableError as error:
                raise StageRaisedError(f"{work}: Release raised") from error

    runner = Runner(replace(wired, orchestrator=Raising(wired.orchestrator)), clock)
    runner.one_pass()
    [alert] = [alert for alert in hub.sent if "work-release" in alert["message"]]
    assert alert["message"] == (
        "A step of work-release raised StageRaisedError; "
        f"Release can't put this round's candidate live: {NOTHING_MADE}."
    )


def test_rule_21_a_pass_that_raises_for_a_reason_names_it_and_not_its_text(
    wired, record, clock, hub
):
    record.raises = SaysWhyError("zz-text-of-the-error", ("the record's database can't be read",))
    with capture_logs() as logs:
        Runner(wired, clock, wait=lambda seconds: True).run(threading.Event())
    [raised] = [log for log in logs if log["event"] == "a pass raised"]
    assert raised["why"] == ["the record's database can't be read"]
    [alert] = [alert for alert in hub.sent if alert["title"] == "An instance's pass raised"]
    assert alert["message"] == (
        "A pass of the instance's runner raised SaysWhyError; the record's database can't be read."
    )
    assert "zz-text-of-the-error" not in str(hub.sent) + str(logs)
