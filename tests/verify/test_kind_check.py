"""Verify's kind check: the version's kind's own check, run on the candidate."""

from typing import Any

import pytest

from sds.checks.result import Answer, Result
from sds.checks.run_check import Found
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.verify.kind_check import CHECK, KindCheck, KindChecks, NoKindCheck, check_kind
from tests.verify.conftest import (
    ASKED_FOR,
    CANDIDATES,
    FIRST,
    KINDS,
    MARKED,
    MARKER,
    SECOND,
    UNCHECKED,
    Recording,
    of_kind,
    result_of,
)

CANDIDATE = CANDIDATES[0]


def checks(*declared: KindCheck) -> KindChecks:
    return KindChecks(KINDS, declared)


def fields(result: Result) -> tuple[str, ...]:
    return (result.check, result.reason, result.examined, *result.notes, str(result))


def run(kind: str, check: Any) -> Result:
    return result_of(check_kind(of_kind(kind), CANDIDATE, checks(KindCheck(FIRST, check))))


# The outcomes when the version's kind picks no check.


def test_a_kind_that_isnt_declared_is_couldnt_check_without_its_text():
    result = result_of(check_kind(of_kind(f"{MARKER}, not declared"), CANDIDATE, checks()))
    assert result.answer is Answer.COULDNT_CHECK
    assert result.check == CHECK
    assert result.reason == "the version's kind isn't a declared kind of change"
    assert all(MARKER not in each for each in fields(result))


def test_a_declared_kind_with_no_check_is_couldnt_check_without_its_text():
    for kind in (UNCHECKED, MARKED):
        declared = checks(KindCheck(FIRST, Recording()))
        result = result_of(check_kind(of_kind(kind.name), CANDIDATE, declared))
        assert result.answer is Answer.COULDNT_CHECK
        assert result.reason == "the version's kind of change has no declared check"
        assert all(kind.name not in each for each in fields(result))


def test_a_kind_is_matched_exactly():
    for near in (f" {FIRST.name}", FIRST.name.upper(), f"{FIRST.name}\u200b"):
        result = run(near, Recording())
        assert result.answer is Answer.COULDNT_CHECK
        assert result.reason == "the version's kind isn't a declared kind of change"


def test_work_the_client_asked_for_has_no_kind_check():
    recording = Recording()
    outcome = check_kind(ASKED_FOR, CANDIDATE, checks(KindCheck(FIRST, recording)))
    assert outcome is NoKindCheck.ASKED_FOR
    assert recording.seen == []


def test_no_kind_check_cant_be_read_as_passed():
    outcome = NoKindCheck.ASKED_FOR
    assert not isinstance(outcome, (Result, Answer))
    assert not hasattr(outcome, "answer")
    with pytest.raises(TypeError, match="no kind check applies"):
        bool(outcome)


# The outcomes of a declared kind's check.


def test_a_clean_count_passes():
    result = run(FIRST.name, Recording(Found(2, "made-up things")))
    assert result.answer is Answer.PASSED
    assert result.check == CHECK
    assert result.examined == "2 made-up things"


def test_a_problem_fails():
    result = run(FIRST.name, Recording(Found(1, "made-up things", ("not of its kind",))))
    assert result.answer is Answer.FAILED
    assert result.reason == "not of its kind"


def test_nothing_examined_is_couldnt_check():
    result = run(FIRST.name, Recording(Found(0, "made-up things")))
    assert result.answer is Answer.COULDNT_CHECK
    assert result.reason == "examined no made-up things"


def test_a_check_that_raises_is_couldnt_check():
    def raises(version, candidate):
        raise RuntimeError("the check broke")

    result = run(FIRST.name, raises)
    assert result.answer is Answer.COULDNT_CHECK
    assert result.reason == "RuntimeError: the check broke"


@pytest.mark.parametrize("said", [True, "passed", Answer.PASSED, Result("made-up", Answer.PASSED)])
def test_a_check_cant_say_passed(said):
    result = run(FIRST.name, lambda version, candidate: said)
    assert result.answer is Answer.COULDNT_CHECK


def test_the_check_is_given_the_version_and_the_candidate():
    given = []
    version = of_kind(FIRST.name)

    def keeps(version, candidate):
        given.append((version, candidate))
        return Found(1, "made-up things")

    check_kind(version, CANDIDATE, checks(KindCheck(FIRST, keeps)))
    assert given == [(version, CANDIDATE)]


# Declaring the checks.


def test_a_check_declared_twice_for_one_kind_is_refused():
    with pytest.raises(ValueError, match="declared twice"):
        checks(KindCheck(FIRST, Recording()), KindCheck(FIRST, Recording()))


def test_a_check_for_a_kind_that_isnt_declared_is_refused():
    with pytest.raises(ValueError, match="isn't a declared kind of change"):
        checks(KindCheck(KindOfChange("made-up undeclared change"), Recording()))


def test_the_kinds_are_a_declared_list():
    with pytest.raises(ValueError, match="kinds of change aren't a declared list"):
        not_declared: Any = [FIRST]
        KindChecks(not_declared, [KindCheck(FIRST, Recording())])


@pytest.mark.parametrize(
    ("kind", "check"),
    [(FIRST.name, Recording()), (None, Recording()), (FIRST, None), (FIRST, "a check")],
)
def test_a_kind_check_is_a_kind_of_change_and_something_to_call(kind: Any, check: Any):
    with pytest.raises(ValueError):
        KindCheck(kind, check)


def test_a_declared_check_that_isnt_a_kind_check_is_refused():
    with pytest.raises(ValueError, match="isn't a kind check"):
        not_a_kind_check: Any = Recording()
        checks(not_a_kind_check)


def test_a_kind_check_is_named_by_its_kind():
    assert KindCheck(SECOND, Recording()).name == SECOND.name


def test_no_checks_declared_is_allowed():
    result = result_of(check_kind(of_kind(FIRST.name), CANDIDATE, KindChecks(KINDS, [])))
    assert result.answer is Answer.COULDNT_CHECK


def test_the_declared_kinds_can_be_empty():
    empty = KindChecks(Declared("kind of change", []), [])
    result = result_of(check_kind(of_kind(FIRST.name), CANDIDATE, empty))
    assert result.reason == "the version's kind isn't a declared kind of change"


# A caller's mistake.


@pytest.mark.parametrize(
    ("version", "candidate", "declared", "match"),
    [
        (ASKED_FOR.content(), CANDIDATE, None, "isn't a proposal version"),
        (ASKED_FOR, CANDIDATE.content(), None, "isn't a candidate"),
        (ASKED_FOR, CANDIDATE, KINDS, "aren't the declared kind checks"),
    ],
)
def test_a_callers_mistake_is_refused(version: Any, candidate: Any, declared: Any, match: str):
    declared = checks() if declared is None else declared
    with pytest.raises(ValueError, match=match):
        check_kind(version, candidate, declared)
