"""House rule 4, end to end: a member's app that's down is restarted, and one that a deploy or a
rollback is acting on isn't. The lane reports the app down as a fact in the member's record, which
starts the work at Intake; Propose's version is the module's; Decide approves it under house rule
4, a machine's approval (rule 31); Make and Verify need nothing; Release restarts the app and reads
its health; Watch and report reads it again after the set time. The app is reported to the Warden
whatever else is true, house rule 4 turned off included. Couldn't check is never down."""

import pytest

from sds.intake.answers import Taken
from sds.intake.kinds_of_fact import APP_DOWN
from sds.intake.restart_lane import AppDown, Then
from sds.members_and_directives.kinds_of_change import BACKUP, RESTART
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import AcceptedByCheck, Outcome, Proposed
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from sds.record.member_entries import Reported
from sds.watch_and_report.app_back import RUNNING
from tests.members_and_directives.restart.conftest import APP, COULDNT, FAILED, NAME, PASSED


def test_house_rule_4_an_app_down_by_accident_is_restarted_and_every_stage_has_its_line(flow):
    [report] = flow.report()

    assert report.answer.taken is Taken.STORED
    [reported] = [entry for entry in flow.member_record.entries(NAME) if type(entry) is Reported]
    assert (reported.kind, reported.values) == (APP_DOWN.name, (("app", APP),))
    assert flow.run().kind is StepKind.FINISHED
    assert len(flow.restarts.restarted) == 1
    assert flow.app.up
    assert [flow.line_at(stage).outcome for stage in Stage] == [
        Outcome.DONE,
        Outcome.DONE,
        Outcome.DONE,
        Outcome.NOTHING_NEEDED,
        Outcome.NOTHING_NEEDED,
        Outcome.DONE,
        Outcome.DONE,
    ]
    assert flow.of(AcceptedByCheck)


def test_house_rule_4_the_version_is_the_modules_and_decide_names_house_rule_4(flow):
    flow.report()
    flow.run()

    [proposed] = flow.of(Proposed)
    assert proposed.by.kind is ActorKind.MODULE
    assert proposed.version.kind == RESTART.name
    assert proposed.version.may_touch.items == ((ItemKind.APP, APP),)
    decide = flow.line_at(Stage.DECIDE)
    assert APPROVED_BY.read(decide.facts) is Approval.A_HOUSE_RULE
    assert "house rule 4" in decide.line


def test_house_rule_4_an_app_that_answers_isnt_reported(flow):
    flow.app.up = True

    assert flow.report() == ()
    assert flow.works() == ()


def test_house_rule_4_turned_off_for_the_member_reports_the_app_and_restarts_nothing(flow):
    flow.lane = flow.a_lane(off=frozenset({NAME.name}))

    assert flow.report() == ()
    assert flow.downs == [AppDown(NAME, APP, Then.TURNED_OFF, 0)]
    assert flow.works() == ()
    assert flow.restarts.asked == []


def beside_a_backup(flow):
    flow.stands(flow.asks(), kind=BACKUP.name)


def beside_stuck_work(flow):
    flow.stands(flow.asks(), flow.answers(), flow.is_stuck())


def beside_a_rollback_stuck_before_the_app_was_back(flow):
    watch = Stage.WATCH_AND_REPORT
    call = (RUNNING, watch)
    flow.stands(flow.asks(*call), flow.answers(*call), flow.is_stuck(*call), stage=watch)


def beside_held_work(flow):
    watch = Stage.WATCH_AND_REPORT
    flow.stands(flow.asks(RUNNING, watch), flow.is_held(), stage=watch)


def beside_work_that_only_waits(flow):
    flow.stands()


def beside_work_watched_after_its_release(flow):
    flow.stands(stage=Stage.WATCH_AND_REPORT)


@pytest.mark.parametrize(
    "beside",
    [
        beside_a_backup,
        beside_stuck_work,
        beside_a_rollback_stuck_before_the_app_was_back,
        beside_held_work,
        beside_work_that_only_waits,
        beside_work_watched_after_its_release,
    ],
)
def test_house_rule_4_a_down_app_is_reported_and_restarted_beside_work_not_acting(flow, beside):
    beside(flow)

    [report] = flow.report()

    assert flow.downs == [AppDown(NAME, APP, Then.RESTARTED, 0)]
    assert report.answer.taken is Taken.STORED
    assert flow.run().kind is StepKind.FINISHED
    assert len(flow.restarts.restarted) == 1


@pytest.mark.parametrize(
    ("name", "stage"),
    [("the write", Stage.RELEASE), (RUNNING, Stage.WATCH_AND_REPORT)],
    ids=["a deploy", "a rollback"],
)
def test_house_rule_4_beside_an_acting_deploy_its_reported_and_restarted_past_the_bound(
    flow, name, stage
):
    flow.stands(flow.asks(name, stage), stage=stage)

    assert flow.report() == ()
    assert flow.downs == [AppDown(NAME, APP, Then.ACTING, 0)]
    flow.now += flow.limits.of(stage)
    assert flow.report() == ()

    flow.later(minutes=5)
    [report] = flow.report()

    assert flow.downs == [AppDown(NAME, APP, Then.RESTARTED, 0)]
    assert report.answer.taken is Taken.STORED
    assert flow.run().kind is StepKind.FINISHED
    assert len(flow.restarts.restarted) == 1


@pytest.mark.parametrize(
    "answers", [[COULDNT] * 3, [FAILED, COULDNT, FAILED]], ids=["no answer", "a mix"]
)
def test_house_rule_4_couldnt_check_never_restarts(flow, answers):
    flow.app.answers = list(answers)

    assert flow.report() == ()
    assert flow.downs == []
    assert flow.works() == ()


def test_house_rule_4_couldnt_check_past_intakes_limit_is_reported_and_starts_nothing(flow):
    flow.app.answers = [COULDNT] * 3
    flow.report()
    flow.later(hours=1, minutes=5)
    flow.app.answers = [COULDNT] * 3

    [report] = flow.report()

    assert report.answer.taken is Taken.COULDNT_CHECK
    assert APP in report.answer.reason
    assert flow.works() == ()


def test_house_rule_4_one_try_that_answers_is_up(flow):
    flow.app.answers = [FAILED, PASSED]

    assert flow.report() == ()
