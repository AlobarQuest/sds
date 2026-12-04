"""Rule 27 at Verify: each round's candidate is checked against its own files read. Round 1's
reply never answers round 2's candidate, and a reply that names another commit is couldn't check,
so what Verify passes is the candidate Release is given."""

from sds.modules.github.files_changed_call import ask
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from sds.verify import touched_files
from tests.orchestrator.verify.conftest import (
    APPROVED_FILE,
    BASE,
    COMMIT,
    OFF_FILE,
    ROUND_2_BASE,
    ROUND_2_COMMIT,
    candidate,
    files_answer,
)

SECOND = candidate(ROUND_2_COMMIT, ROUND_2_BASE)


def to_round_2(verifying, read=None):
    """Fail round 1 on a file off the list, then step until round 2's files read has its reply:
    the files read of the ask with a file on the list, or `read`."""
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
    flow.step()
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


def test_rule_27_a_round_2_reply_naming_round_1s_commit_is_couldnt_check(verifying):
    to_round_2(verifying, read=files_answer([APPROVED_FILE], BASE, COMMIT))
    assert touched_files.CHECK in str(verifying.raised())
    lines = [(each.round, each.outcome) for each in verifying.verify_lines()]
    assert lines == [(1, Outcome.FAILED)]
