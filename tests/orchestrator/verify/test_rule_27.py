"""Rule 27 at Verify: each round's candidate is checked against its own files read and its own
locked version read. Round 1's reply never answers round 2's candidate, and a reply that names
another commit is couldn't check, so what Verify passes is the candidate Release is given."""

import pytest

from sds.modules.github import locked_version_call, member_checks_call
from sds.modules.github.files_changed_call import ask
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from sds.verify import member_checks, touched_files
from sds.verify.dependency_move import BASE_HOLDS_OLD, COMMIT_HOLDS_NEW
from sds.verify.stage import COMMIT_CHECKED
from tests.orchestrator.verify.conftest import (
    APPROVED_FILE,
    BASE,
    COMMIT,
    NAME,
    NEW,
    OFF_FILE,
    PASSED,
    ROUND_2_BASE,
    ROUND_2_COMMIT,
    candidate,
    checks_answer,
    files_answer,
    locked_answer,
)

SECOND = candidate(ROUND_2_COMMIT, ROUND_2_BASE)


def to_round_2(verifying, read=None):
    """Fail round 1 on a file off the list, then step until round 2's files read and member's
    checks read have their replies: the files read of the ask with a file on the list, or
    `read`."""
    flow = verifying.flow
    verifying.paths = frozenset({OFF_FILE})
    verifying.to_the_check()
    assert verifying.outcome() is Outcome.FAILED
    flow.run_to(Stage.MAKE)
    assert flow.visits()[-1] == (Stage.MAKE, 2)
    flow.record.add(verifying.made(SECOND, round=2))
    verifying.paths = frozenset({APPROVED_FILE})
    verifying.read = read
    flow.run_to(Stage.VERIFY)
    for _ in range(4):
        flow.step()
    return flow


def test_rule_27_round_2_makes_its_own_call_for_its_own_candidate(verifying):
    to_round_2(verifying)
    calls = [(each.round, each.call.ask) for each in verifying.files_calls()]
    assert calls == [(1, ask(BASE, COMMIT)), (2, ask(ROUND_2_BASE, ROUND_2_COMMIT))]


def test_rule_27_round_2_checks_round_2s_candidate_against_round_1s_version(verifying):
    flow = to_round_2(verifying)
    assert flow.step().kind is StepKind.RAN
    lines = [(each.round, each.outcome) for each in verifying.verify_lines()]
    assert lines == [(1, Outcome.FAILED), (2, Outcome.DONE)]
    assert verifying.kinds_check.seen == [candidate(), SECOND]


def test_rule_27_round_2_reads_the_member_checks_on_its_own_commit(verifying):
    to_round_2(verifying)
    calls = [(each.round, each.call.ask) for each in verifying.checks_calls()]
    assert calls == [
        (1, member_checks_call.ask(COMMIT)),
        (2, member_checks_call.ask(ROUND_2_COMMIT)),
    ]


def test_rule_27_the_done_line_names_the_commit_it_checked(verifying):
    to_round_2(verifying)
    verifying.flow.step()
    line = verifying.verify_lines()[-1].line
    assert line.endswith(f"; {COMMIT_CHECKED}: {ROUND_2_COMMIT}")
    assert COMMIT not in line


def test_rule_27_a_round_2_member_checks_reply_about_round_1s_commit_is_couldnt_check(verifying):
    verifying.checks = checks_answer(PASSED, COMMIT)
    to_round_2(verifying)
    assert member_checks.CHECK in str(verifying.raised())
    lines = [(each.round, each.outcome) for each in verifying.verify_lines()]
    assert lines == [(1, Outcome.FAILED)]


def test_rule_27_a_round_2_reply_naming_round_1s_commit_is_couldnt_check(verifying):
    to_round_2(verifying, read=files_answer([APPROVED_FILE], BASE, COMMIT))
    assert touched_files.CHECK in str(verifying.raised())
    lines = [(each.round, each.outcome) for each in verifying.verify_lines()]
    assert lines == [(1, Outcome.FAILED)]


def update_to_round_2(updating, locked=None):
    """Fail round 1 on a commit that doesn't hold the approved new version, then step until round
    2's locked version read and member's checks read have their replies: the read of the ask as
    approved, or `locked`."""
    flow = updating.flow
    updating.at_commit = "1.5.0"
    updating.to_the_checks()
    assert updating.outcome() is Outcome.FAILED
    flow.run_to(Stage.MAKE)
    flow.record.add(updating.made(SECOND, round=2))
    updating.at_commit = NEW
    updating.locked = locked
    flow.run_to(Stage.VERIFY)
    for _ in range(6):
        flow.step()
    return flow


def test_rule_27_round_2_makes_its_own_locked_version_read_for_its_own_candidate(updating):
    flow = update_to_round_2(updating)
    calls = [(each.round, each.call.ask) for each in updating.locked_calls()]
    assert calls == [
        (1, locked_version_call.ask(NAME, BASE, COMMIT)),
        (2, locked_version_call.ask(NAME, ROUND_2_BASE, ROUND_2_COMMIT)),
    ]
    assert flow.step().kind is StepKind.RAN
    lines = [(each.round, each.outcome) for each in updating.verify_lines()]
    assert lines == [(1, Outcome.FAILED), (2, Outcome.DONE)]


ANOTHER = {
    "round 1's": locked_answer(base=BASE, commit=COMMIT),
    "another dependency's": locked_answer(
        name="right-pad", base=ROUND_2_BASE, commit=ROUND_2_COMMIT
    ),
    "another base's": locked_answer(base="5" * 40, commit=ROUND_2_COMMIT),
    "another commit's": locked_answer(base=ROUND_2_BASE, commit="5" * 40),
}


@pytest.mark.parametrize("locked", ANOTHER.values(), ids=ANOTHER)
def test_rule_27_a_locked_version_read_for_anything_but_round_2s_ask_is_couldnt_check(
    updating, locked
):
    update_to_round_2(updating, locked)
    raised = str(updating.raised())
    assert BASE_HOLDS_OLD in raised
    assert COMMIT_HOLDS_NEW in raised
    lines = [(each.round, each.outcome) for each in updating.verify_lines()]
    assert lines == [(1, Outcome.FAILED)]
