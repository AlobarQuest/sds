"""Each of SDS's kinds of change has its own check (D-122). A rotation's is its secret store
module's check step (`sds.verify.rotation`); each other kind's is run on the approved version's
dependency: the two updates compare its old and new version by major number; house rule 7's patch
checks that its new version is later and outside the advisory's vulnerable range."""

from dataclasses import replace

import pytest

from sds.checks.result import Answer, Result
from sds.members_and_directives.kinds_of_change import (
    BACKUP,
    KINDS_OF_CHANGE,
    RESTART,
    ROTATION,
    SECURITY_PATCH,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.propose.advisory import Advisory
from sds.propose.dependency import Dependency
from sds.verify.dependency_kinds import KIND_CHECKS, NO_ADVISORY, NO_DEPENDENCY
from sds.verify.kind_check import CHECK, check_kind
from tests.verify.conftest import CANDIDATES, of_kind, result_of

DEPENDENCY_KINDS = [kind for kind in KINDS_OF_CHANGE if kind not in (ROTATION, RESTART, BACKUP)]
ADVISORY = Advisory(ids=("1096302",), vulnerable="<4.17.21 || >=5.0.0 <5.0.2")


def answer_of(
    kind: str, old: str | None, new: str = "", advisory: Advisory | None = None
) -> Result:
    dependency = None if old is None else Dependency(name="left-pad", old=old, new=new)
    version = replace(of_kind(kind), dependency=dependency, advisory=advisory)
    return result_of(check_kind(version, CANDIDATES[0], KIND_CHECKS))


def test_every_declared_kind_of_a_dependency_has_its_check():
    for kind in DEPENDENCY_KINDS:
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


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("4.17.20", "4.17.21", Answer.PASSED),
        ("4.17.20", "6.0.0", Answer.PASSED),
        ("4.17.20", "4.17.19", Answer.FAILED),
        ("4.17.20", "5.0.1", Answer.FAILED),
        ("4.17.20", "4.17.20", Answer.FAILED),
    ],
    ids=["the fix", "past a major", "lower", "still in the range", "unchanged"],
)
def test_a_patch_moves_to_a_later_version_outside_the_vulnerable_range(old, new, expected):
    result = answer_of(SECURITY_PATCH.name, old, new, ADVISORY)
    assert (result.check, result.answer) == (CHECK, expected)


def test_a_patch_with_no_advisory_is_couldnt_check_never_a_pass():
    result = answer_of(SECURITY_PATCH.name, "4.17.20", "4.17.21")
    assert (result.answer, result.reason) == (Answer.COULDNT_CHECK, NO_ADVISORY)


@pytest.mark.parametrize("kind", DEPENDENCY_KINDS)
def test_a_version_of_any_kind_with_no_dependency_is_couldnt_check(kind):
    result = answer_of(kind.name, None, advisory=ADVISORY)
    assert (result.answer, result.reason) == (Answer.COULDNT_CHECK, NO_DEPENDENCY)


@pytest.mark.parametrize("kind", DEPENDENCY_KINDS)
def test_the_check_reads_the_approved_version_and_never_the_candidate(kind):
    version = replace(
        of_kind(kind.name),
        dependency=Dependency(name="left-pad", old="1.2.3", new="1.4.0"),
        advisory=ADVISORY,
    )
    answers = {result_of(check_kind(version, candidate, KIND_CHECKS)) for candidate in CANDIDATES}
    assert len(answers) == 1
