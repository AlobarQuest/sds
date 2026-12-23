"""The runner's alerts for house rule 4's lane: an app that's down is an alert, resolved when
it's back, a restart started is logged, and restarts past their limit, couldn't check, and a refusal
are each an alert keyed by the member, whose message names the member and never an error's text."""

from dataclasses import replace

from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert
from sds.intake.answers import Refusal, couldnt_check, refused, started
from sds.intake.restart_lane import AppBack, AppDown, RestartReport, Then
from sds.record.member_entries import MemberName
from tests.instance.run.conftest import named
from tests.intake.npm.conftest import MEMBER as THE_MEMBER

MEMBER = MemberName.of(THE_MEMBER)


class Fixed:
    def __init__(self, *reports):
        self.reports = reports

    def report(self, now):
        return self.reports


def sent_for(wired, clock, hub, *reports):
    Runner(replace(wired, reporters=named(Fixed(*reports))), clock).one_pass()
    return [alert for alert in hub.sent if alert["title"] in {a.title for a in RunnerAlert}]


def is_down(then=Then.RESTARTED):
    return AppDown(MEMBER, "zz-app", then)


def test_an_app_thats_down_is_one_alert_that_says_what_sds_does(wired, clock, hub):
    lane = Fixed(is_down())
    runner = Runner(replace(wired, reporters=named(lane)), clock)

    runner.one_pass()
    lane.reports = (is_down(Then.RESTART_OPEN),)
    runner.one_pass()

    [alert] = [each for each in hub.sent if each["title"] == RunnerAlert.APP_DOWN.title]
    assert (alert["severity"], alert["status"]) == ("critical", "firing")
    assert MEMBER.name in alert["message"] and "zz-app" in alert["message"]
    assert Then.RESTARTED.value in alert["message"]


def test_an_app_thats_back_resolves_the_alert_on_the_same_key(wired, clock, hub):
    down, back = sent_for(wired, clock, hub, is_down(), AppBack(MEMBER, "zz-app"))

    assert back["status"] == "resolved"
    assert back["key"] == down["key"]
    assert MEMBER.name in back["message"] and "zz-app" in back["message"]


def test_a_restart_started_is_no_alert(wired, clock, hub):
    assert sent_for(wired, clock, hub, RestartReport(MEMBER, started("work-1"))) == []


def test_restarts_past_their_limit_are_an_alert_naming_the_member(wired, clock, hub):
    [alert] = sent_for(wired, clock, hub, RestartReport(MEMBER, None))

    assert alert["title"] == RunnerAlert.RESTARTS_PAST_THE_LIMIT.title
    assert alert["severity"] == "critical"
    assert MEMBER.name in alert["message"]


def test_couldnt_check_and_a_refusal_are_alerts_and_neither_hides_the_other(wired, clock, hub):
    unsure, refusal = sent_for(
        wired,
        clock,
        hub,
        RestartReport(MEMBER, couldnt_check("the health of the app zz-app couldn't be checked")),
        RestartReport(MEMBER, refused(Refusal.NOT_A_MEMBER)),
    )

    assert unsure["title"] == RunnerAlert.REPORT_COULDNT_CHECK.title
    assert refusal["title"] == RunnerAlert.REPORT_REFUSED.title
    assert unsure["key"] != refusal["key"]
    assert "zz-app" in unsure["message"]


def test_the_client_s_members_unread_is_an_alert_for_the_client(wired, clock, hub):
    [alert] = sent_for(wired, clock, hub, RestartReport(None, couldnt_check("unread")))

    assert "the client's members" in alert["message"]
