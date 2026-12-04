"""Rule 30: everything that arrives from outside SDS is checked before it's used. A dependency's
version text comes from a member's files, so Verify's comparisons read only SemVer 2.0.0's full
form, and anything else is couldn't check."""

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.verify.major_version import to_a_new_major_version, within_its_major_version

COMPARISONS = (within_its_major_version, to_a_new_major_version)

UNREADABLE = [
    "",
    " 1.2.3",
    "1.2.3 ",
    "1. 2.3",
    "1.2.3\t",
    "v1.2.3",
    "V1.2.3",
    "^1.2.3",
    "~1.2.3",
    ">=1.2.3",
    "=1.2.3",
    "1.x",
    "1.2",
    "1",
    "1.2.3.4",
    "1.2.x",
    "01.2.3",
    "1.02.3",
    "1.2.03",
    "١.2.3",  # Arabic-Indic one
    "１.2.3",  # full-width one
    "1.٢.3",
    "1.2.3\n",
    "\n1.2.3",
    "1.2.3-",
    "1.2.3+",
    "1.2.3-01",
    "1.2.3-rc..1",
    "1.2.3+b..5",
    "1.2.3-ré",
    "1" * 5000 + ".0.0",
]


@pytest.mark.parametrize("comparison", COMPARISONS)
@pytest.mark.parametrize("text", UNREADABLE)
def test_rule_30_an_old_version_that_isnt_semver_is_couldnt_check(comparison, text):
    result = run_check("made-up check", lambda: comparison(text, "1.2.3"))
    assert result.answer is Answer.COULDNT_CHECK
    assert result.reason == "the old version isn't a full SemVer version"


@pytest.mark.parametrize("comparison", COMPARISONS)
@pytest.mark.parametrize("text", UNREADABLE)
def test_rule_30_a_new_version_that_isnt_semver_is_couldnt_check(comparison, text):
    result = run_check("made-up check", lambda: comparison("1.2.3", text))
    assert result.answer is Answer.COULDNT_CHECK
    assert result.reason == "the new version isn't a full SemVer version"


@pytest.mark.parametrize("comparison", COMPARISONS)
@pytest.mark.parametrize(
    "text",
    [
        "0.0.0",
        "1.0.0-0",
        "1.0.0-alpha.1",
        "1.0.0-x-y.7z.92",
        "1.0.0+20130313144700",
        "1.0.0-a+b-c.0",
    ],
)
def test_rule_30_a_full_semver_version_is_read(comparison, text):
    result = run_check("made-up check", lambda: comparison(text, text))
    assert result.answer is not Answer.COULDNT_CHECK
