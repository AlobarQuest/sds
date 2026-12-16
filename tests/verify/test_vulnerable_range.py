"""A vulnerable range, as npm's advisory data gives it: read in a narrow form, or couldn't check;
whether a version is in it; and the lowest published fix outside it (house rule 7)."""

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.verify.vulnerable_range import NOT_READ as RANGE_NOT_READ
from sds.verify.vulnerable_range import lowest_fix, read_range

IN = [
    ("<4.17.21", "4.17.20"),
    ("<=4.17.21", "4.17.21"),
    (">=2.0.0 <2.0.3", "2.0.2"),
    (">1.0.0", "1.0.1"),
    ("=1.2.3", "1.2.3"),
    ("1.2.3", "1.2.3"),
    ("<1.0.0 || >=2.0.0 <2.1.1", "2.1.0"),
    ("<1.0.0 || >=2.0.0 <2.1.1", "0.9.9"),
    ("*", "9.9.9"),
    ("<2.0.0", "2.0.0-rc.1"),
]
OUT = [
    ("<4.17.21", "4.17.21"),
    (">=2.0.0 <2.0.3", "1.9.9"),
    (">=2.0.0 <2.0.3", "2.0.3"),
    (">1.0.0", "1.0.0"),
    ("=1.2.3", "1.2.4"),
    ("<1.0.0 || >=2.0.0 <2.1.1", "1.5.0"),
]
NOT_READ = ["", " ", "^1.2.0", "~1.2.0", "1.x", "1.2", ">= 1.2.0", "1.0.0 - 2.0.0", "<1.0.0 ||", 7]


@pytest.mark.parametrize(("vulnerable", "version"), IN)
def test_a_version_in_the_range_is_held(vulnerable, version):
    assert read_range(vulnerable).holds(version) is True


@pytest.mark.parametrize(("vulnerable", "version"), OUT)
def test_a_version_outside_the_range_is_not_held(vulnerable, version):
    assert read_range(vulnerable).holds(version) is False


@pytest.mark.parametrize("text", NOT_READ)
def test_a_range_not_in_the_form_read_is_couldnt_check_and_not_repeated(text):
    with pytest.raises(CouldntCheckError) as raised:
        read_range(text)
    assert str(raised.value) == RANGE_NOT_READ


def test_a_version_that_isnt_semver_is_couldnt_check():
    with pytest.raises(CouldntCheckError):
        read_range("<1.0.0").holds("1.0")


def test_the_lowest_published_release_outside_the_range_and_later_is_the_fix():
    published = ["4.17.20", "4.17.22", "4.17.21", "4.17.21-rc.1", "4.17.19", "5.0.0"]
    assert lowest_fix("4.17.20", published, read_range("<4.17.21")) == "4.17.21"


def test_the_fix_crosses_a_major_version_when_that_is_the_only_fix():
    published = ["1.0.0", "1.2.0", "2.0.0", "2.1.0"]
    assert lowest_fix("1.0.0", published, read_range("<2.0.0")) == "2.0.0"


def test_a_lower_version_outside_the_range_is_never_the_fix():
    published = ["0.9.0", "1.0.0", "1.1.0"]
    assert lowest_fix("1.0.0", published, read_range(">=1.0.0")) is None


def test_no_published_version_outside_the_range_is_no_fix():
    assert lowest_fix("1.0.0", ["1.0.0", "1.1.0"], read_range("*")) is None
