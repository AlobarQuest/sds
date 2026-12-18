"""After the merge on the conveyor: the step reads the member's footprint Release part, as every
step that runs Release's stage does, and a step that waits on a reply reads nothing. An app that
doesn't deploy gives Release's done line, then Watch and report runs and asks to delete the round
branch. A reader that isn't joined, that raises, or that gives another member's part is a refused
step. An app that deploys asks for the default branch's head first."""

import pytest

from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.branch_writer import round_branch
from sds.modules.github.files_changed_call import MODULE
from sds.orchestrator.conveyor import (
    ANOTHER_MEMBERS_PART,
    NO_RELEASE_PARTS,
    StepKind,
)
from sds.orchestrator.entries import Called, Outcome, StageLine
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from sds.release.deploy import HEAD
from sds.release.stage import DOESNT_DEPLOY, NotByTheModuleError
from tests.orchestrator.release_part.conftest import Reader, never_asked
from tests.release.after_the_merge.conftest import (
    ANOTHER_CLIENTS_MEMBER,
    ANOTHER_MEMBER,
    THE_MEMBER,
    AfterTheMerge,
    deploys,
    doesnt_deploy,
    gives,
)
from tests.release.conftest import ANSWERS, COMMIT, MARKER, put_reply


def release_lines(flow):
    return [line for line in flow.of(StageLine) if line.stage is Stage.RELEASE]


@pytest.mark.parametrize("name", ["done", "already there"])
def test_an_app_that_doesnt_deploy_gives_the_done_line_then_watch_and_report_runs(name):
    releasing = AfterTheMerge()
    releasing.answer = ANSWERS[name]
    flow = releasing.to_the_reply()
    assert flow.step().kind is StepKind.RAN
    [line] = release_lines(flow)
    assert (line.round, line.outcome) == (1, Outcome.DONE)
    assert line.line == f"the candidate's commit {COMMIT} {DOESNT_DEPLOY}"
    assert (line.names, line.facts) == ((), ())
    # Read before the write, and after it.
    assert releasing.reader.asked == [MemberName.of(THE_MEMBER)] * 2
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)
    assert flow.step().kind is StepKind.RAN
    [called] = [entry for entry in flow.of(Called) if entry.stage is Stage.WATCH_AND_REPORT]
    assert called.call.name == asked_to_delete(round_branch(flow.work_name(), 1), COMMIT)
    assert releasing.reader.asked == [MemberName.of(THE_MEMBER)] * 2


def test_with_no_reader_joined_the_step_is_refused_and_adds_nothing():
    releasing = AfterTheMerge()
    flow = releasing.to_the_reply()
    flow.release_parts = None
    kept = list(flow.record.kept)
    step = flow.step()
    assert (step.kind, step.reason) == (StepKind.REFUSED, NO_RELEASE_PARTS)
    assert flow.record.kept == kept


class FootprintUnreadError(Exception):
    pass


def raises(member):
    raise FootprintUnreadError(f"the footprint said {MARKER}")


def test_a_reader_that_raises_is_a_refused_step_naming_its_type_alone():
    releasing = AfterTheMerge()
    flow = releasing.to_the_reply()
    flow.release_parts = Reader(raises)
    kept = list(flow.record.kept)
    step = flow.step()
    assert step.kind is StepKind.REFUSED
    assert step.reason == "the footprint Release part couldn't be read: FootprintUnreadError"
    assert flow.record.kept == kept


class NoFootprintKeptError(Exception):
    """What a reader raises for a member with no footprint kept."""


def none_kept(member):
    raise NoFootprintKeptError


def test_a_member_with_no_footprint_kept_is_unread_and_never_gives_a_done_line():
    releasing = AfterTheMerge()
    flow = releasing.to_the_reply()
    flow.release_parts = Reader(none_kept)
    for _ in range(2):
        assert flow.step().kind is StepKind.REFUSED
    assert release_lines(flow) == []


def by_position(*parts):
    """A reader's answer of any shape, as an unchecked reader might give."""
    return lambda member: parts


ANOTHER_MEMBERS = {
    "the member read is another": gives(ANOTHER_MEMBER, doesnt_deploy()),
    "the part is another member's": gives(THE_MEMBER, doesnt_deploy(ANOTHER_MEMBER)),
    "both are another member's": gives(ANOTHER_MEMBER, doesnt_deploy(ANOTHER_MEMBER)),
    "another client's member of the same name": gives(
        ANOTHER_CLIENTS_MEMBER, doesnt_deploy(ANOTHER_CLIENTS_MEMBER)
    ),
    "no member": gives("member-1", doesnt_deploy()),
    "no part": gives(THE_MEMBER, "doesn't deploy"),
}


@pytest.mark.parametrize("read", ANOTHER_MEMBERS.values(), ids=ANOTHER_MEMBERS.keys())
def test_a_part_for_another_member_or_not_a_part_is_refused(read):
    releasing = AfterTheMerge()
    flow = releasing.to_the_reply()
    flow.release_parts = Reader(read)
    step = flow.step()
    assert (step.kind, step.reason) == (StepKind.REFUSED, ANOTHER_MEMBERS_PART)
    assert release_lines(flow) == []


def test_an_answer_of_the_wrong_shape_is_a_refused_step():
    releasing = AfterTheMerge()
    flow = releasing.to_the_reply()
    flow.release_parts = Reader(by_position(THE_MEMBER, doesnt_deploy(), "more"))
    step = flow.step()
    assert step.kind is StepKind.REFUSED
    assert step.reason == "the footprint Release part couldn't be read: ValueError"


def test_a_reply_not_in_yet_makes_no_read():
    releasing = AfterTheMerge()
    releasing.answer_by_try = {1: None}
    flow = releasing.to_release()
    assert flow.step().kind is StepKind.RAN
    flow.release_parts = Reader(never_asked)
    assert flow.step().kind is StepKind.WAITING
    assert flow.step().kind is StepKind.WAITING


def test_a_couldnt_check_asked_again_reads_the_part_then_waits_with_no_read():
    releasing = AfterTheMerge()
    releasing.answer_by_try = {1: ANSWERS["couldn't check"], 2: None}
    flow = releasing.to_the_reply()
    assert flow.step().kind is StepKind.RAN
    assert len(releasing.reader.asked) == 2
    flow.release_parts = Reader(never_asked)
    assert flow.step().kind is StepKind.WAITING


def test_a_refused_write_reads_the_part_and_gives_the_failed_line():
    releasing = AfterTheMerge()
    releasing.answer = ANSWERS["refused: BRANCH_MOVED"]
    flow = releasing.to_the_reply()
    assert flow.step().kind is StepKind.RAN
    [line] = release_lines(flow)
    assert line.outcome is Outcome.FAILED
    assert len(releasing.reader.asked) == 2


def test_an_app_that_deploys_asks_for_the_default_branchs_head():
    releasing = AfterTheMerge(deploys())
    flow = releasing.to_the_reply()
    assert flow.step().kind is StepKind.RAN
    assert releasing.calls()[-1].call.name == HEAD
    assert release_lines(flow) == []
    assert set(releasing.reader.asked) == {MemberName.of(THE_MEMBER)}


def test_a_persons_reply_raises_as_the_stages_raise():
    releasing = AfterTheMerge()
    flow = releasing.flow
    del flow.modules[MODULE]
    flow.person.script = lambda placed: put_reply(ANSWERS["done"], by=flow.client)
    releasing.to_the_reply()
    releasing.raised(NotByTheModuleError)
