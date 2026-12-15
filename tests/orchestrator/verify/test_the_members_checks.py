"""Verify on the member's own checks and on what they run: a failed check fails the round, a check
not yet completed is asked again and then holds the work at Verify, and a candidate that changes a
workflow file or a script fails."""

from sds.checks.result import Answer
from sds.modules.github.member_checks_call import NOT_DONE, MemberChecks
from sds.modules.github.reader import MANIFEST
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.verify import checks_untouched, member_checks
from sds.verify.stage import COMMIT_CHECKED
from tests.orchestrator.verify.conftest import APPROVED_FILE, COMMIT, REQUIRED, checks_answer

WORKFLOW = ".github/workflows/ci.yml"


def may_touch(*paths):
    return WhatItMayTouch(tuple((ItemKind.FILE_PATH, path) for path in (APPROVED_FILE, *paths)))


def the_line(verifying):
    [line] = verifying.verify_lines()
    return line.line


def test_every_required_check_passed_is_done_naming_the_commit(verifying):
    verifying.to_the_check()
    assert verifying.outcome() is Outcome.DONE
    line = the_line(verifying)
    assert f"{member_checks.CHECK}: passed" in line
    assert f"{COMMIT_CHECKED}: {COMMIT}" in line


def test_a_required_check_that_failed_fails_the_round(verifying):
    verifying.member_checks = MemberChecks(Answer.FAILED, REQUIRED, ("tests",))
    verifying.to_the_check()
    assert verifying.outcome() is Outcome.FAILED
    assert f"{member_checks.CHECK}: failed" in the_line(verifying)


def test_a_check_not_yet_completed_is_asked_again_then_holds_the_work_at_verify(verifying):
    verifying.member_checks = MemberChecks(Answer.COULDNT_CHECK, reason=NOT_DONE)
    verifying.to_the_check()
    verifying.through_the_tries()
    assert member_checks.CHECK in str(verifying.raised())
    assert len(verifying.checks_calls()) == TRIES
    assert verifying.verify_lines() == []


def test_a_check_that_completes_on_a_later_try_is_the_one_judged(verifying):
    pending = MemberChecks(Answer.COULDNT_CHECK, reason=NOT_DONE)
    verifying.checks_by_try = {1: checks_answer(pending)}
    flow = verifying.to_the_check()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    assert verifying.outcome() is Outcome.DONE


def test_a_candidate_that_changes_a_workflow_file_fails_and_reads_no_scripts(verifying):
    verifying.paths = frozenset({APPROVED_FILE, WORKFLOW})
    verifying.to_the_check(may_touch=may_touch(WORKFLOW))
    assert verifying.outcome() is Outcome.FAILED
    assert f"{checks_untouched.CHECK}: failed" in the_line(verifying)
    assert verifying.scripts_calls() == []


def test_a_candidate_that_changes_a_script_fails(verifying):
    verifying.paths = frozenset({APPROVED_FILE, MANIFEST})
    verifying.differ = True
    flow = verifying.to_the_check(may_touch=may_touch(MANIFEST))
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    assert verifying.outcome() is Outcome.FAILED
    assert f"{checks_untouched.CHECK}: failed" in the_line(verifying)


def test_a_manifest_with_the_same_scripts_passes(verifying):
    verifying.paths = frozenset({APPROVED_FILE, MANIFEST})
    flow = verifying.to_the_check(may_touch=may_touch(MANIFEST))
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    assert verifying.outcome() is Outcome.DONE
    assert len(verifying.scripts_calls()) == 1
