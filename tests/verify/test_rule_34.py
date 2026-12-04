"""Rule 34: Make can't change what Verify checks. The kind check is picked from the proposal
version's kind alone, before the candidate is read, so nothing in the candidate picks, skips, or
tunes it."""

import inspect

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import Found
from sds.make.candidate import Candidate
from sds.verify.kind_check import KindCheck, KindChecks, check_kind
from tests.verify.conftest import CANDIDATES, FIRST, KINDS, SECOND, Recording, of_kind, result_of


def answer(kind: str, candidate: Candidate, checks: KindChecks) -> Answer:
    return result_of(check_kind(of_kind(kind), candidate, checks)).answer


def test_rule_34_candidates_that_differ_run_the_same_check_for_the_same_version():
    first, second = Recording(), Recording()
    checks = KindChecks(KINDS, [KindCheck(FIRST, first), KindCheck(SECOND, second)])
    for candidate in CANDIDATES:
        assert answer(FIRST.name, candidate, checks) is Answer.PASSED
    assert first.seen == list(CANDIDATES)
    assert second.seen == []


def test_rule_34_a_candidate_naming_another_kind_doesnt_pick_its_check():
    first, second = Recording(), Recording(Found(1, "made-up things", ("not of its kind",)))
    checks = KindChecks(KINDS, [KindCheck(FIRST, first), KindCheck(SECOND, second)])
    naming_second = CANDIDATES[2]
    assert answer(FIRST.name, naming_second, checks) is Answer.PASSED
    assert answer(SECOND.name, naming_second, checks) is Answer.FAILED
    assert first.seen == [naming_second]
    assert second.seen == [naming_second]


@pytest.mark.parametrize("candidate", CANDIDATES)
def test_rule_34_no_candidate_skips_the_check(candidate):
    failing = Recording(Found(1, "made-up things", ("not of its kind",)))
    checks = KindChecks(KINDS, [KindCheck(FIRST, failing)])
    assert answer(FIRST.name, candidate, checks) is Answer.FAILED
    assert failing.seen == [candidate]


def test_rule_34_the_pick_is_given_the_kind_and_nothing_else():
    assert list(inspect.signature(KindChecks.picked).parameters) == ["self", "kind"]
