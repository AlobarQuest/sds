"""Each of SDS's two kinds of change has its own check (D-122), run on the approved version's
dependency: its old and new version, compared by major number."""

from dataclasses import replace

import pytest

from sds.checks.result import Answer, Result
from sds.members_and_directives.kinds_of_change import (
    KINDS_OF_CHANGE,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.propose.dependency import Dependency
from sds.verify.dependency_kinds import KIND_CHECKS, NO_DEPENDENCY
from sds.verify.kind_check import CHECK, check_kind
from tests.verify.conftest import CANDIDATES, of_kind, result_of


def answer_of(kind: str, old: str | None, new: str = "") -> Result:
    dependency = None if old is None else Dependency(name="left-pad", old=old, new=new)
    version = replace(of_kind(kind), dependency=dependency)
    return result_of(check_kind(version, CANDIDATES[0], KIND_CHECKS))


def test_every_declared_kind_has_its_check():
    for kind in KINDS_OF_CHANGE:
        assert callable(KIND_CHECKS.picked(kind.name))


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("1.2.3", "1.4.0", Answer.PASSED),
        ("1.2.3", "2.0.0", Answer.FAILED),
        ("2.0.0", "1.9.9", Answer.FAILED),
    ],
)
def test_within_its_major_version_compares_the_approved_major_numbers(old, new, expected):
    result = answer_of(WITHIN_ITS_MAJOR_VERSION.name, old, new)
    assert (result.check, result.answer) == (CHECK, expected)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("1.2.3", "2.0.0", Answer.PASSED),
        ("1.2.3", "1.9.0", Answer.FAILED),
        ("3.0.0", "2.0.0", Answer.FAILED),
    ],
)
def test_to_a_new_major_version_compares_the_approved_major_numbers(old, new, expected):
    result = answer_of(TO_A_NEW_MAJOR_VERSION.name, old, new)
    assert (result.check, result.answer) == (CHECK, expected)


@pytest.mark.parametrize("kind", list(KINDS_OF_CHANGE))
def test_a_version_of_either_kind_with_no_dependency_is_couldnt_check(kind):
    result = answer_of(kind.name, None)
    assert (result.answer, result.reason) == (Answer.COULDNT_CHECK, NO_DEPENDENCY)


@pytest.mark.parametrize("kind", list(KINDS_OF_CHANGE))
def test_the_check_reads_the_approved_version_and_never_the_candidate(kind):
    version = replace(
        of_kind(kind.name), dependency=Dependency(name="left-pad", old="1.2.3", new="1.4.0")
    )
    answers = {result_of(check_kind(version, candidate, KIND_CHECKS)) for candidate in CANDIDATES}
    assert len(answers) == 1
