"""Rule 34: Make can't change what Verify checks. The kind check is picked from the proposal
version's kind alone, before the candidate is read, so nothing in the candidate picks, skips, or
tunes it. A dependency update's two checks of its move come from the approved version's dependency
alone, and a candidate can't leave them out."""

from dataclasses import replace

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import Found
from sds.make.candidate import Candidate
from sds.members_and_directives.kinds_of_change import KINDS_OF_CHANGE
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.locked_version_call import ASKED_AT_BASE, ASKED_AT_COMMIT
from sds.propose.dependency import Dependency
from sds.propose.proposal_version import ProposalVersion
from sds.verify.dependency_kinds import KIND_CHECKS
from sds.verify.dependency_move import (
    BASE_HOLDS_OLD,
    COMMIT_HOLDS_NEW,
    LockedRead,
    checked,
    to_read,
)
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


def test_rule_34_the_check_is_picked_from_the_kind_alone_before_the_candidate_is_read():
    order: list[object] = []

    def reads(version: ProposalVersion, candidate: Candidate) -> Found:
        order.append(candidate)
        return Found(1, "made-up things")

    checks = KindChecks(KINDS, [KindCheck(FIRST, reads)])
    picked = checks.picked

    def picks(*given: str) -> object:
        order.append(given)
        return picked(*given)

    vars(checks)["picked"] = picks
    for candidate in CANDIDATES:
        order.clear()
        assert answer(FIRST.name, candidate, checks) is Answer.PASSED
        assert order == [(FIRST.name,), candidate]


UPDATE = Dependency(name="left-pad", old="1.2.3", new="1.4.0")


@pytest.mark.parametrize("kind", list(KINDS_OF_CHANGE))
def test_rule_34_a_dependency_kinds_check_reads_the_approved_version_alone(kind):
    version = replace(of_kind(kind.name), dependency=UPDATE)
    answers = [check_kind(version, each, KIND_CHECKS) for each in CANDIDATES]
    assert answers == [answers[0]] * len(CANDIDATES)
    no_dependency = replace(version, dependency=None)
    for candidate in CANDIDATES:
        result = result_of(check_kind(no_dependency, candidate, KIND_CHECKS))
        assert result.answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize("candidate", CANDIDATES)
def test_rule_34_no_candidate_skips_or_passes_the_dependency_checks(candidate):
    """A candidate with no base and commit can't be read, so both checks are couldn't check: never
    left out, and never passed. Any other candidate is read, and what each check compares with is
    the approved version's."""
    results = to_read(UPDATE, candidate)
    if candidate.commit is None:
        assert type(results) is tuple
        assert [result.check for result in results] == [BASE_HOLDS_OLD, COMMIT_HOLDS_NEW]
        assert {result.answer for result in results} == {Answer.COULDNT_CHECK}
    else:
        assert results == LockedRead(UPDATE.name, candidate.base, candidate.commit)


def test_rule_34_what_the_dependency_checks_compare_with_comes_from_the_approved_version():
    reads = (
        GitHubAnswer(ASKED_AT_BASE, Read.THE_ANSWER, "1.2.3"),
        GitHubAnswer(ASKED_AT_COMMIT, Read.THE_ANSWER, "1.4.0"),
    )
    passed = checked(UPDATE, *reads)
    assert [result.answer for result in passed] == [Answer.PASSED] * 2
    another = Dependency(name="left-pad", old="1.2.3", new="1.5.0")
    assert [result.answer for result in checked(another, *reads)] == [
        Answer.PASSED,
        Answer.FAILED,
    ]
