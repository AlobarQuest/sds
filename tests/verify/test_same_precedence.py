"""Whether two full versions have the same precedence (D-159): equal release numbers and equal
pre-release parts, build metadata ignored. A text that isn't a full version is couldn't check."""

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.verify.major_version import same_precedence

SAME = [
    ("1.2.0", "1.2.0"),
    ("1.2.0", "1.2.0+build2"),
    ("1.2.0+build1", "1.2.0+build2"),
    ("1.2.0-rc.1", "1.2.0-rc.1+b-9"),
    ("1.0.0-alpha.1", "1.0.0-alpha.1"),
    ("10.0.0-2", "10.0.0-2"),
]
DIFFERENT = [
    ("1.2.0", "1.2.1"),
    ("1.2.0", "1.2.0-rc.1"),
    ("1.2.0", "1.3.0"),
    ("1.2.0", "2.2.0"),
    ("1.0.0-alpha", "1.0.0-alpha.1"),
    ("1.0.0-alpha.1", "1.0.0-alpha.beta"),
    ("1.0.0-2", "1.0.0-10"),
    ("1.0.0-rc.1", "1.0.0-RC.1"),
    ("1.0.0-1", "1.0.0-a"),
]


@pytest.mark.parametrize(("a", "b"), SAME)
def test_the_same_precedence_in_either_order(a, b):
    assert same_precedence(a, b) is True
    assert same_precedence(b, a) is True


@pytest.mark.parametrize(("a", "b"), DIFFERENT)
def test_another_precedence_in_either_order(a, b):
    assert same_precedence(a, b) is False
    assert same_precedence(b, a) is False


@pytest.mark.parametrize("text", ["1.2", "v1.2.0", "1.2.0.0", "01.2.0", "1.2.0-", "", None, 120])
def test_a_text_that_isn_t_a_full_version_is_couldn_t_check(text):
    with pytest.raises(CouldntCheckError):
        same_precedence(text, "1.2.0")
    with pytest.raises(CouldntCheckError):
        same_precedence("1.2.0", text)
