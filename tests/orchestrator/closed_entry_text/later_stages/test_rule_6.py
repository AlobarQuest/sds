"""Rule 6 and D-151, at Release and at Watch and report, where only the Warden closes: the close
says whether Release merged the candidate, naming its commit, or couldn't check (build quality 2);
and what Watch and report had read of the running commit before the close (D-152)."""

from datetime import timedelta

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Outcome, StageLine, Stopped, Stuck
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_account import account_of
from sds.orchestrator.stages import Stage
from sds.release.stage import PUT
from tests.orchestrator.close.conftest import KnowsOneToken
from tests.orchestrator.close_waiting.conftest import past_the_limit, waiting_on
from tests.orchestrator.closed_entry_text.conftest import TOKEN, close, ended
from tests.orchestrator.conftest import START, InMemoryRecord
from tests.orchestrator.watch_and_report.conftest import OTHER, Watching
from tests.release.conftest import ANSWERS, BASE, COMMIT, INSTANCE, WORK, AtRelease, put_reply

CANDIDATE = f"the candidate {COMMIT}, on the base {BASE}"
MERGED = f"Release had merged {CANDIDATE}, and hadn't deployed it"
NOT_MERGED = f"Release hadn't merged {CANDIDATE}"
COULDNT_CHECK = f"Release couldn't check whether it had merged {CANDIDATE}"
NOTHING_TO_READ = "Release deployed no app, so Watch and report had nothing to read"
NO_READ_YET = "Watch and report had no reply yet to its read of the running commit"
READ_COULDNT_CHECK = "Watch and report couldn't check the running commit"


def read_the_commit(commit):
    return f"Watch and report read that the app runs the commit {commit}"


def account(entries):
    place = where_it_stands(WORK, entries)
    assert place is not None
    return account_of(place, entries)


@pytest.mark.parametrize("answer", ["done", "already there"])
def test_rule_6_a_close_at_release_after_a_merge_names_the_merged_commit(answer):
    entries = AtRelease().reply(put_reply(ANSWERS[answer])).entries()
    assert account(entries) == MERGED


def test_rule_6_a_close_at_release_after_a_refused_merge_says_it_wasnt_merged():
    entries = AtRelease().reply(put_reply(ANSWERS["refused: GITHUB"])).entries()
    assert account(entries) == NOT_MERGED


def test_rule_6_a_close_at_release_with_no_reply_to_the_write_says_it_wasnt_merged():
    assert account(AtRelease().entries()) == NOT_MERGED


def test_rule_6_a_close_at_release_that_couldnt_check_the_merge_never_says_fine():
    entries = AtRelease().reply(put_reply(ANSWERS["couldn't check"])).entries()
    assert account(entries) == COULDNT_CHECK


def test_rule_6_a_close_after_releases_done_line_names_the_line_not_a_merge():
    """Release's line is in the record, and the work hasn't moved on yet."""
    entries = AtRelease().reply(put_reply(ANSWERS["done"])).entries()
    at = {"work": WORK, "stage": Stage.RELEASE, "round": 1, "by": INSTANCE, "at": START}
    done = StageLine(**at, outcome=Outcome.DONE, line="released")
    assert account((*entries, done)) == "Release had given its line: done"


def test_rule_6_the_wardens_close_of_stuck_merged_work_keeps_the_text():
    """The deploy refused after the merge (D-143): the work is stuck, and the Warden closes it."""
    record = InMemoryRecord()
    for entry in AtRelease().reply(put_reply(ANSWERS["done"])).entries():
        record.add(entry)
    at = {"work": WORK, "stage": Stage.RELEASE, "round": 1, "by": INSTANCE, "at": START}
    record.add(Stuck(**at, call_name=PUT))
    limits = TimeLimits({stage: timedelta(hours=1) for stage in Stage})
    arrived = CloseArrival(work=WORK, token=TOKEN, at=START)
    assert close_the_work(record, KnowsOneToken(TOKEN), arrived, limits=limits) == STORED
    [closed] = [entry for entry in record.kept if type(entry) is Closed]
    assert closed.account == MERGED


def test_rule_6_a_close_waiting_on_another_commit_names_the_commit_the_app_reported():
    watching = waiting_on("another commit")
    assert close(watching.flow) == STORED
    assert ended(watching.flow).account == read_the_commit(OTHER)


def test_rule_6_a_close_waiting_on_a_read_that_couldnt_check_says_so():
    watching = waiting_on("a read that couldn't check")
    assert close(watching.flow) == STORED
    assert ended(watching.flow).account == READ_COULDNT_CHECK


def test_rule_6_a_close_before_the_first_read_replied_says_nothing_was_read_yet():
    watching = Watching(deployed=True)
    flow = watching.run_to_watch_and_report()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    flow.now = past_the_limit(watching)
    assert close(flow) == STORED
    assert ended(flow).account == NO_READ_YET


def test_rule_6_a_close_of_work_whose_app_isnt_deployed_says_there_was_nothing_to_read():
    watching = Watching()
    flow = watching.run_to(Stage.WATCH_AND_REPORT)
    flow.record.add(
        Stopped(
            work=flow.work,
            stage=Stage.WATCH_AND_REPORT,
            round=1,
            by=flow.instance,
            at=flow.now,
            reason="made up",
        )
    )
    assert close(flow) == STORED
    assert ended(flow).account == NOTHING_TO_READ


def test_rule_6_watch_and_reports_own_line_stays_as_built_after_the_close():
    watching = waiting_on("another commit")
    flow = watching.flow
    assert close(flow) == STORED
    assert watching.run().kind is StepKind.FINISHED
    [line] = watching.lines()
    assert OTHER not in line.line
