"""House rule 4's failure paths: a refused restart is stuck at Release with the refusal in the
record; a restart asked again restarts the app once; a lane run again starts no second restart;
restarts past their limit start none and are reported for an alert; and an app still failing after
its restart waits at Release, or raises at Watch and report, for an alert; and a restart waits at
Release while the member's deploy is acting."""

from datetime import timedelta

import pytest

from sds.identity_and_secrets import restart_call
from sds.intake.answers import Taken
from sds.intake.restart_lane import AppBack, AppDown, Then
from sds.orchestrator.conveyor import RESTART_READ_WAITS, StageRaisedError, StepKind
from sds.orchestrator.entries import Moved, Outcome, Replied, Retried, Stuck
from sds.orchestrator.stages import Stage
from sds.release.restart import MOST_READS
from sds.watch_and_report.restart import StillDownError
from tests.members_and_directives.restart.conftest import APP, COULDNT, FAILED, NAME


def test_a_refused_restart_is_stuck_at_release_with_the_refusal(flow):
    flow.restarts.refuse = True
    flow.report()

    assert flow.run().kind is StepKind.STUCK

    [stuck] = flow.of(Stuck)
    assert stuck.stage is Stage.RELEASE
    [refusal] = [
        entry.reply.data
        for entry in flow.of(Replied)
        if (entry.stage, entry.call_name) == (Stage.RELEASE, stuck.call_name)
    ]
    assert restart_call.read_reply(
        refusal, APP, restart_call.ask_id_of(flow.work_name(), 0)
    ).refusal
    assert flow.restarts.restarted == []


def test_a_restart_asked_again_after_couldnt_check_restarts_the_app_once(flow):
    flow.restarts.unsure = 1
    flow.report()

    assert flow.run().kind is StepKind.FINISHED

    [first, second] = flow.restarts.asked
    assert first == second == (APP, restart_call.ask_id_of(flow.work_name(), 0))
    assert len(flow.restarts.restarted) == 1


def test_the_wardens_retry_after_couldnt_check_asks_with_a_new_ask_id(flow):
    flow.restarts.unsure = 3
    flow.report()
    with pytest.raises(StageRaisedError):
        flow.run()
    last = [entry for entry in flow.of(Replied) if entry.stage is Stage.RELEASE][-1]
    flow.record.add(
        Retried(
            work=flow.work,
            stage=Stage.RELEASE,
            round=1,
            by=flow.warden,
            at=flow.now,
            call_name=last.call_name,
        )
    )

    assert flow.run().kind is StepKind.FINISHED

    ids = [ask_id for _, ask_id in flow.restarts.asked]
    assert len(ids) == 4
    assert len(set(ids[:3])) == 1
    assert ids[3] != ids[0]
    assert len(flow.restarts.restarted) == 1


def test_the_lane_run_again_while_the_restart_is_open_starts_no_second_work(flow):
    flow.report()
    flow.later(minutes=10)

    assert flow.report() == ()
    assert [down.then for down in flow.downs] == [Then.RESTART_OPEN]
    assert len(flow.works()) == 1


def test_the_lane_waits_its_set_time_between_runs(flow):
    flow.app.up = True
    flow.report()
    flow.app.up = False
    flow.later(minutes=1)

    assert flow.report() == ()
    assert flow.app.reads == 1


def test_restarts_past_their_limit_start_none_and_are_reported(flow):
    flow.lane = flow.a_lane(attempts=1)
    flow.report()
    flow.run()
    flow.app.up = False
    flow.later(minutes=10)

    [report] = flow.report()

    assert report.past_the_limit and report.member == NAME
    assert flow.downs == [AppDown(NAME, APP, Then.PAST_THE_LIMIT)]
    assert len(flow.works()) == 1


def test_a_restart_counts_from_when_release_asked_it(flow):
    flow.lane = flow.a_lane(attempts=1)
    flow.report()
    flow.later(hours=2)
    flow.run()
    flow.app.up = False
    flow.later(minutes=10)

    [report] = flow.report()

    assert report.past_the_limit
    assert len(flow.works()) == 1


def test_each_restart_the_wardens_retry_asks_counts_toward_the_limit(flow):
    flow.lane = flow.a_lane(attempts=2)
    flow.restarts.unsure = 3
    flow.report()
    with pytest.raises(StageRaisedError):
        flow.run()
    last = [entry for entry in flow.of(Replied) if entry.stage is Stage.RELEASE][-1]
    flow.record.add(
        Retried(
            work=flow.work,
            stage=Stage.RELEASE,
            round=1,
            by=flow.warden,
            at=flow.now,
            call_name=last.call_name,
        )
    )
    flow.run()
    flow.app.up = False
    flow.later(minutes=10)

    [report] = flow.report()

    assert report.past_the_limit
    assert len(flow.works()) == 1


def test_restarts_outside_the_window_dont_count(flow):
    flow.lane = flow.a_lane(attempts=1)
    flow.report()
    flow.run()
    flow.app.up = False
    flow.later(hours=2)

    [report] = flow.report()

    assert not report.past_the_limit
    assert len(flow.works()) == 2


def test_an_app_still_failing_after_its_restart_waits_at_release_between_reads(flow):
    flow.wait = 60
    flow.app.stays_down = True
    flow.report()

    step = flow.run()

    assert (step.kind, step.reason) == (StepKind.WAITING, RESTART_READ_WAITS)
    reads = flow.app.reads
    flow.later(seconds=61)
    assert flow.run().kind is StepKind.WAITING
    assert flow.app.reads == reads + 1
    assert len(flow.restarts.restarted) == 1


def test_an_app_failing_again_after_the_set_time_raises_at_watch_and_report(flow):
    flow.report()
    flow.run_to(Stage.WATCH_AND_REPORT)
    assert flow.line_at(Stage.RELEASE).outcome is Outcome.DONE
    flow.app.answers = [FAILED] * 3

    with pytest.raises(StageRaisedError) as raised:
        flow.run()

    assert type(raised.value.__cause__) is StillDownError


def test_an_app_that_never_answers_after_its_restart_is_stuck_after_the_last_read(flow):
    flow.app.stays_down = True
    flow.report()

    assert flow.run().kind is StepKind.STUCK

    [stuck] = flow.of(Stuck)
    assert stuck.stage is Stage.RELEASE
    assert stuck.call_name.endswith(f"read {MOST_READS}")
    assert len(flow.restarts.restarted) == 1


def test_zero_attempts_reports_the_app_and_starts_no_restart(flow):
    flow.lane = flow.a_lane(attempts=0)

    assert flow.report() == ()
    assert flow.downs == [AppDown(NAME, APP, Then.NO_ATTEMPTS)]
    assert flow.works() == ()


def test_an_app_down_again_after_a_restart_brought_it_back_is_reported_back_once(flow):
    for expected in ([], [AppBack(NAME, APP)]):
        flow.app.up = False
        flow.report()
        assert flow.backs == expected
        flow.later(minutes=10)
        flow.report()
        assert flow.backs == []
        flow.run()
        flow.later(minutes=10)


def test_a_record_that_cant_be_read_for_a_while_reports_no_app_back(flow):
    flow.report()
    flow.run()
    flow.app.up = False
    flow.later(minutes=10)
    flow.report()
    read = flow.record.entries

    def no_answer(work):
        raise ConnectionError("made-up")

    flow.record.entries = no_answer
    flow.later(minutes=10)
    flow.report()
    assert [down.then for down in flow.downs] == [Then.COULDNT_CHECK]
    assert flow.backs == []

    flow.record.entries = read
    flow.later(minutes=10)
    flow.report()
    assert flow.backs == []


def test_a_record_that_cant_be_read_still_reports_the_app_down_and_restarts_nothing(flow):
    class NoAnswer:
        def works(self):
            raise ConnectionError("zz-database-said")

    flow.lane = flow.a_lane(works=NoAnswer())
    assert flow.report() == ()
    assert flow.downs == [AppDown(NAME, APP, Then.COULDNT_CHECK)]
    flow.later(hours=1, minutes=5)

    [report] = flow.report()

    assert report.answer.taken is Taken.COULDNT_CHECK
    assert "zz-database-said" not in report.answer.reason
    assert flow.works() == ()


def test_a_health_read_that_raises_is_couldnt_check_for_its_member_alone(flow):
    def raising(host, path):
        raise ValueError("zz-reader-said")

    flow.lane = flow.a_lane(health=raising, couldnt_check_after=timedelta(0))
    flow.report()
    flow.later(minutes=10)

    [report] = flow.report()

    assert report.member == NAME
    assert report.answer.taken is Taken.COULDNT_CHECK
    assert "zz-reader-said" not in report.answer.reason


def test_an_app_taken_down_by_a_deploy_that_began_during_its_reads_isnt_restarted(flow):
    read = flow.app.read

    def read_as_a_deploy_begins(host, path):
        if flow.app.reads == 0:
            flow.stands(flow.asks())
        return read(host, path)

    flow.lane = flow.a_lane(health=read_as_a_deploy_begins)

    assert flow.report() == ()
    assert [down.then for down in flow.downs] == [Then.ACTING]
    assert len(flow.works()) == 1


def test_a_restart_waits_at_release_beside_the_members_deploy_and_asks_once_it_leaves(flow):
    flow.report()
    standing = flow.stands(flow.asks())

    step = flow.run()

    assert step.kind is StepKind.WAITING
    assert standing in step.reason
    assert flow.restarts.asked == []

    flow.record.add(
        Moved(work=standing, stage=Stage.WATCH_AND_REPORT, round=1, by=flow.instance, at=flow.now)
    )

    assert flow.run().kind is StepKind.FINISHED
    assert len(flow.restarts.asked) == 1


def test_it_says_whom_it_looked_at_whole_so_a_condition_thats_gone_closes(flow):
    flow.app.answers = [COULDNT] * 3
    flow.report()
    assert flow.lane.looked == {None}

    flow.report()
    assert flow.lane.looked == set()

    flow.app.up = True
    flow.later(minutes=5)
    flow.report()
    assert flow.lane.looked == {None, NAME}


def test_a_down_app_whose_restarts_limit_wasnt_asked_isnt_looked_at_whole(flow):
    flow.stands(flow.asks("the write", Stage.RELEASE), stage=Stage.RELEASE)
    flow.report()
    assert [down.then for down in flow.downs] == [Then.ACTING]
    assert flow.lane.looked == {None}
