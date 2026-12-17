"""House rule 4, end to end: a member's app that's down by accident is restarted, and an app that's
down by design isn't. The lane reports the app down as a fact in the member's record, which starts
the work at Intake; Propose's version is the module's; Decide approves it under house rule 4, a
machine's approval (rule 31); Make and Verify need nothing; Release restarts the app and reads its
health; Watch and report reads it again after the set time. Down by design is house rule 4 turned
off for the member, or the member's work standing at Release or Watch and report. Couldn't check is
never down."""

from datetime import UTC, datetime

import pytest

from sds.intake.answers import Taken
from sds.intake.kinds_of_fact import APP_DOWN
from sds.members_and_directives.kinds_of_change import RESTART
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import AcceptedByCheck, Happened, Moved, Outcome, Proposed
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from sds.record.member_entries import Reported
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


def test_house_rule_4_turned_off_for_the_member_reports_nothing(flow):
    flow.lane = flow.a_lane(off=frozenset({NAME.name}))

    assert flow.report() == ()
    assert flow.works() == ()
    assert flow.restarts.asked == []


@pytest.mark.parametrize("stage", [Stage.RELEASE, Stage.WATCH_AND_REPORT])
def test_house_rule_4_the_members_work_at_release_or_watch_is_down_by_design(flow, stage):
    standing = "reported fact: a deploy of member-a"
    flow.record.add(
        Happened(
            work=standing,
            stage=Stage.INTAKE,
            round=1,
            by=flow.module_actor,
            at=datetime(2026, 12, 17, 11, tzinfo=UTC),
            client=NAME.client,
            member=NAME.name,
            fact="a deploy",
            kind="a security patch",
        )
    )
    flow.record.add(Moved(work=standing, stage=stage, round=1, by=flow.instance, at=flow.now))

    assert flow.report() == ()
    assert flow.works() == (standing,)


@pytest.mark.parametrize(
    "answers", [[COULDNT] * 3, [FAILED, COULDNT, FAILED]], ids=["no answer", "a mix"]
)
def test_house_rule_4_couldnt_check_never_restarts(flow, answers):
    flow.app.answers = list(answers)

    assert flow.report() == ()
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
