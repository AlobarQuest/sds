"""Rule 34 at Verify's stage, on the conveyor: each check that the candidate can't change runs
there, so a candidate that one of them fails is failed. The checks themselves are
`tests/verify/test_rule_34.py`'s."""

from sds.checks.result import Answer
from sds.modules.github.member_checks_call import MemberChecks
from sds.modules.github.reader import MANIFEST
from sds.orchestrator.entries import Outcome
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.verify import checks_untouched, kind_check, member_checks
from sds.verify.dependency_move import COMMIT_HOLDS_NEW
from tests.orchestrator.verify.conftest import APPROVED_FILE, FAILS, OLD, REQUIRED

WORKFLOW = ".github/workflows/ci.yml"


def may_touch(path):
    """A version that lets the candidate touch `path` too, so the files check passes it."""
    return WhatItMayTouch(tuple((ItemKind.FILE_PATH, each) for each in (APPROVED_FILE, path)))


def failed_checks(verifying):
    """The checks that failed the candidate, by name, from the failed line Verify's stage added."""
    assert verifying.outcome() is Outcome.FAILED
    parts = verifying.verify_lines()[-1].line.split("; ")
    return [name for name, said in (part.split(": ", 1) for part in parts) if said[:6] == "failed"]


def test_rule_34_verifys_stage_fails_an_approved_change_to_a_workflow_file(verifying):
    verifying.paths = frozenset({APPROVED_FILE, WORKFLOW})
    verifying.to_the_check(may_touch=may_touch(WORKFLOW))
    assert failed_checks(verifying) == [checks_untouched.CHECK]


def test_rule_34_verifys_stage_fails_an_approved_change_to_the_manifests_scripts(verifying):
    verifying.paths = frozenset({APPROVED_FILE, MANIFEST})
    verifying.differ = True
    flow = verifying.to_the_check(may_touch=may_touch(MANIFEST))
    flow.step()
    flow.step()
    assert failed_checks(verifying) == [checks_untouched.CHECK]


def test_rule_34_verifys_stage_runs_the_approved_kinds_check(verifying):
    verifying.kinds_check.found = FAILS
    verifying.to_the_check()
    assert failed_checks(verifying) == [kind_check.CHECK]


def test_rule_34_verifys_stage_checks_the_approved_dependencys_move(updating):
    updating.at_commit = OLD
    updating.to_the_checks()
    assert failed_checks(updating) == [COMMIT_HOLDS_NEW]


def test_rule_34_verifys_stage_fails_a_candidate_whose_members_checks_failed(verifying):
    verifying.member_checks = MemberChecks(Answer.FAILED, REQUIRED, ("tests",))
    verifying.to_the_check()
    assert failed_checks(verifying) == [member_checks.CHECK]
