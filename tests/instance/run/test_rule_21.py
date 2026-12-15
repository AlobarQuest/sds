"""Rule 21, the runner's part: work never waits silently. A pass that raises is logged and raised as
an alert, and the loop goes on; a step that raises is an alert for its work, and the other works
go on; a reporter's couldn't check is an alert, and starts nothing."""

import threading

from structlog.testing import capture_logs

from sds.instance.run import Runner
from sds.orchestrator.entries import Moved, Proposed
from sds.orchestrator.stages import Stage
from tests.instance.conftest import INSTANCE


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
    assert titles.count("An instance's pass raised") == 2
    assert "zz-database-said" not in str(hub.sent)


def test_rule_21_a_step_that_raises_is_alerted_and_the_other_works_go_on(wired, record, clock, hub):
    # Work at Intake with no first entry from a door: Intake's stage raises for it.
    record.add(Moved(work="work-broken", stage=Stage.INTAKE, round=1, by=INSTANCE, at=clock()))
    with capture_logs() as logs:
        Runner(wired, clock).one_pass()
    [raised] = [log for log in logs if log["event"] == "a step raised"]
    assert (raised["work"], raised["error"]) == ("work-broken", "StageRaisedError")
    assert "An instance's step raised: work-broken" in [alert["title"] for alert in hub.sent]
    assert Proposed in [type(entry) for entry in record.kept]


def test_rule_21_a_reporters_couldnt_check_is_alerted_and_starts_nothing(
    wired, record, clock, hub, dependencies
):
    dependencies.raises = OSError("zz-github-said")
    with capture_logs() as logs:
        Runner(wired, clock).one_pass()
    assert record.kept == []
    [alert] = hub.sent
    assert alert["title"] == "A report couldn't check: member-a"
    assert "OSError" in alert["message"]
    assert "zz-github-said" not in str(hub.sent) + str(logs)


def test_rule_21_a_report_raised_again_sends_the_same_alert(wired, clock, hub, dependencies):
    dependencies.raises = OSError("zz")
    runner = Runner(wired, clock)
    runner.one_pass()
    clock.later(60)
    runner.one_pass()
    first, again = hub.sent
    assert first["key"] == again["key"]
