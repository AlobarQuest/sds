"""Verify's comparisons of a dependency's old and new version (D-122): within its major version,
and to a new major version."""

from collections.abc import Callable

import pytest

from sds.checks.result import Answer, Result
from sds.checks.run_check import Found, run_check
from sds.verify.major_version import (
    is_a_full_version,
    is_a_release_version,
    release_numbers,
    to_a_new_major_version,
    within_its_major_version,
)

type Comparison = Callable[[str, str], Found]

COMPARISONS = (within_its_major_version, to_a_new_major_version)

# Distinctive, so a test can show no part of a version text appears in a result.
MARKED = "7.31.4-zq"
MARKED_NEWER = "8.31.4-zq"
MARKED_UNREADABLE = "v7.31.4-zq"


def answer_of(comparison: Comparison, old: str, new: str) -> Result:
    return run_check("made-up check", lambda: comparison(old, new))


def fields(result: Result) -> tuple[str, ...]:
    return (result.check, result.reason, result.examined, *result.notes, str(result))


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("1.2.3", "1.4.0", Answer.PASSED),
        ("1.2.3", "2.0.0", Answer.FAILED),
        ("2.0.0", "1.9.9", Answer.FAILED),
        ("1.0.0-rc.1+b5", "1.0.1", Answer.PASSED),
        ("1.0.0", "2.0.0-rc.1+b5", Answer.FAILED),
    ],
)
def test_within_its_major_version_passes_only_when_the_major_numbers_are_equal(old, new, expected):
    assert answer_of(within_its_major_version, old, new).answer is expected


def test_within_its_major_version_passes_an_unchanged_or_lower_version_with_the_same_major():
    # The comparison stays as D-122 wrote it. D-123's unchanged or lowered version fails in Verify's
    # check that the commit holds the approved new version, not here.
    assert answer_of(within_its_major_version, "1.2.3", "1.2.3").answer is Answer.PASSED
    assert answer_of(within_its_major_version, "1.4.0", "1.2.3").answer is Answer.PASSED


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("1.2.3", "2.0.0", Answer.PASSED),
        ("1.2.3", "1.9.0", Answer.FAILED),
        ("3.0.0", "2.0.0", Answer.FAILED),
        ("0.9.0", "1.0.0", Answer.PASSED),
        ("9.0.0", "10.0.0", Answer.PASSED),
        ("10.0.0", "9.0.0", Answer.FAILED),
        ("1.0.0-rc.1+b5", "2.0.0-alpha+exp.sha.5114f85", Answer.PASSED),
    ],
)
def test_to_a_new_major_version_passes_only_when_the_new_major_is_greater(old, new, expected):
    assert answer_of(to_a_new_major_version, old, new).answer is expected


def test_each_comparison_examines_one_version_change():
    for comparison in COMPARISONS:
        found = comparison("1.2.3", "2.0.0")
        assert found.count == 1
        assert len(found.problems) <= 1
        assert found.unchecked == ()


def test_a_failed_comparison_says_why():
    within = answer_of(within_its_major_version, "1.2.3", "2.0.0")
    assert within.reason == "the new major number isn't the old one's"
    new_major = answer_of(to_a_new_major_version, "2.0.0", "1.0.0")
    assert new_major.reason == "the new major number isn't greater than the old one's"


@pytest.mark.parametrize("comparison", COMPARISONS)
@pytest.mark.parametrize(
    ("old", "new"),
    [
        (MARKED, MARKED),
        (MARKED, MARKED_NEWER),
        (MARKED_NEWER, MARKED),
        (MARKED_UNREADABLE, MARKED),
        (MARKED, MARKED_UNREADABLE),
    ],
)
def test_no_result_repeats_a_version_text(comparison, old, new):
    result = answer_of(comparison, old, new)
    texts = {old, new, "7.31.4", "8.31.4", "zq", "31"}
    assert all(text not in each for each in fields(result) for text in texts)


@pytest.mark.parametrize("comparison", COMPARISONS)
@pytest.mark.parametrize("wrong", [None, 1, 1.0, b"1.2.3", ["1.2.3"]])
def test_a_version_that_isnt_text_is_the_callers_mistake(comparison, wrong):
    for old, new in ((wrong, "1.2.3"), ("1.2.3", wrong)):
        with pytest.raises(ValueError) as raised:
            comparison(old, new)
        assert "1.2.3" not in str(raised.value)
        assert repr(wrong) not in str(raised.value)


@pytest.mark.parametrize("comparison", COMPARISONS)
def test_a_subclass_of_text_is_the_callers_mistake(comparison):
    class Text(str):
        pass

    with pytest.raises(ValueError):
        comparison(Text("1.2.3"), "2.0.0")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1.2.3", True),
        ("1.0.0-rc.1+b5", True),
        (MARKED, True),
        (MARKED_UNREADABLE, False),
        ("1.2", False),
        ("1.2.3\n", False),
        (None, False),
        (b"1.2.3", False),
    ],
)
def test_is_a_full_version_says_whether_a_text_is_semvers_full_form(text, expected):
    assert is_a_full_version(text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("6.0.0", True),
        ("0.0.0", True),
        ("12345678901234567890.0.1", True),
        ("6", False),
        ("6.0", False),
        ("6.0.0-rc.1", False),
        ("6.0.0+b1", False),
        ("06.0.0", False),
        ("v6.0.0", False),
        ("6.0.0\n", False),
        (None, False),
        (b"6.0.0", False),
    ],
)
def test_is_a_release_version_takes_only_the_three_numbers(text, expected):
    assert is_a_release_version(text) is expected


def test_the_three_numbers_ignore_a_pre_release_and_a_build_part():
    assert release_numbers("6.0.0-rc.1", "new") == release_numbers("6.0.0", "new")
    assert release_numbers("6.0.0+b1", "new") == release_numbers("6.0.0", "new")
    assert release_numbers("6.0.0-rc.1+b-1.2", "new") == release_numbers("6.0.0", "new")


@pytest.mark.parametrize(
    ("lower", "higher"),
    [
        ("5.9.9", "6.0.0"),
        ("6.0.9", "6.1.0"),
        ("6.1.0", "7.0.0"),
        ("9.0.0", "10.0.0"),
        ("1.2.9", "1.2.10"),
        ("99999999999999999999.0.0", "100000000000000000000.0.0"),
        ("1.99999999999999999999.0", "1.100000000000000000000.0"),
        (f"{'9' * 5000}.0.0", f"1{'0' * 5000}.0.0"),
        (f"1.{'9' * 5000}.0", f"1.1{'0' * 5000}.0"),
        (f"1.0.{'9' * 5000}", f"1.0.1{'0' * 5000}"),
    ],
)
def test_the_three_numbers_order_as_numbers_major_first(lower, higher):
    assert release_numbers(lower, "new") < release_numbers(higher, "new")


@pytest.mark.parametrize("wrong", [MARKED_UNREADABLE, "6.0", "", None, b"6.0.0"])
def test_the_three_numbers_of_a_text_that_isnt_a_full_version_is_couldnt_check(wrong):
    def check() -> Found:
        return Found(1, "x", (repr(release_numbers(wrong, "new")),))

    result = run_check("made-up check", check)
    assert result.answer is Answer.COULDNT_CHECK
    assert result.reason == "the new version isn't a full SemVer version"
