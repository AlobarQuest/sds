"""Whether one full version is later than another, by SemVer 2.0.0's precedence (D-123)."""

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.verify.major_version import is_later

# SemVer 2.0.0, section 11's own examples, lowest first.
IN_ORDER = (
    "1.0.0-alpha",
    "1.0.0-alpha.1",
    "1.0.0-alpha.beta",
    "1.0.0-beta",
    "1.0.0-beta.2",
    "1.0.0-beta.11",
    "1.0.0-rc.1",
    "1.0.0",
    "2.0.0",
    "2.1.0",
    "2.1.1",
)


@pytest.mark.parametrize("lower", range(len(IN_ORDER)))
def test_each_of_semvers_examples_is_later_than_every_one_before_it(lower):
    for higher in range(len(IN_ORDER)):
        assert is_later(IN_ORDER[lower], IN_ORDER[higher]) is (higher > lower)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("1.9.0", "1.10.0"),
        ("1.0.9", "1.0.10"),
        ("9.0.0", "10.0.0"),
        ("1.0.0-2", "1.0.0-10"),
        ("1.0.0-999", "1.0.0-a"),
        ("1.0.0-Z", "1.0.0-a"),
        ("1.0.0-a-b", "1.0.0-a-c"),
        ("1.0.0-rc.1+b-9", "1.0.0-rc.2+b-1"),
    ],
)
def test_numbers_compare_numerically_and_identifiers_by_semvers_rules(old, new):
    assert is_later(old, new) is True
    assert is_later(new, old) is False


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("1.2.3", "1.2.3"),
        ("1.2.3+build.1", "1.2.3+build.2"),
        ("1.2.3", "1.2.3+a-b"),
        ("1.0.0-rc.1+x", "1.0.0-rc.1"),
    ],
)
def test_equal_precedence_is_not_later(old, new):
    assert is_later(old, new) is False
    assert is_later(new, old) is False


@pytest.mark.parametrize("text", ["1.2", "v1.2.3", "1.2.3-", "01.2.3", "1.2.3-01", " 1.2.3", ""])
def test_text_that_isnt_a_full_version_is_couldnt_check_without_repeating_it(text):
    for old, new in ((text, "1.2.3"), ("1.2.3", text)):
        with pytest.raises(CouldntCheckError) as raised:
            is_later(old, new)
        assert "isn't a full SemVer version" in str(raised.value)
        if text.strip():
            assert text.strip() not in str(raised.value)


def test_a_number_too_long_for_an_int_still_compares_numerically():
    long, longer = "9" * 5000, "1" + "0" * 5000
    for lower, higher in (
        (f"{long}.0.0", f"{longer}.0.0"),
        (f"1.{long}.0", f"1.{longer}.0"),
        (f"1.0.{long}", f"1.0.{longer}"),
        (f"1.0.0-{long}", f"1.0.0-{longer}"),
    ):
        assert is_later(lower, higher) is True
        assert is_later(higher, lower) is False


@pytest.mark.parametrize("given", [(1, "1.0.0"), ("1.0.0", None)])
def test_a_version_that_isnt_text_is_refused(given):
    with pytest.raises(ValueError, match="must each be text"):
        is_later(*given)
