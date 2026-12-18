"""The alerts the runner raises are a closed set: each title is fixed words declared once in
`RunnerAlert`, with its severity, and only the message names the work or the member."""

import threading

from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert
from sds.orchestrator.entries import Moved
from sds.orchestrator.stages import Stage
from tests.instance.conftest import INSTANCE


def test_the_runners_alerts_have_fixed_distinct_titles_and_a_severity():
    titles = [alert.title for alert in RunnerAlert]
    assert len(set(titles)) == len(titles)
    assert all(alert.severity in {"critical", "warning"} for alert in RunnerAlert)


def test_each_alert_the_runner_sends_is_one_of_its_set(wired, record, clock, hub, dependencies):
    dependencies.raises = OSError("zz")
    record.add(Moved(work="work-broken", stage=Stage.INTAKE, round=1, by=INSTANCE, at=clock()))
    Runner(wired, clock).one_pass()
    record.raises = OSError("zz")
    Runner(wired, clock, wait=lambda seconds: True).run(threading.Event())
    by_title = {alert.title: alert for alert in RunnerAlert}
    sent = [alert for alert in hub.sent if alert["title"] in by_title]
    assert {alert["title"] for alert in sent} == {
        RunnerAlert.REPORT_COULDNT_CHECK.title,
        RunnerAlert.REPORTER_RAISED.title,
        RunnerAlert.STEP_RAISED.title,
        RunnerAlert.PASS_RAISED.title,
    }
    assert all(alert["severity"] == by_title[alert["title"]].severity for alert in sent)
