"""Verify's comparisons of a dependency's old and new version, by major number (D-122).

A version text comes from a member's files, from outside SDS (rule 30), so only SemVer 2.0.0's full
form is read: anything else is couldn't check. Pre-release and build parts are read but not
compared. No reason here repeats a version text or any part of one: it names the old or the new.
"""

import re

from sds.checks.run_check import CouldntCheckError, Found

_NUMBER = r"(?:0|[1-9][0-9]*)"
_PRE_RELEASE_PART = r"(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
_BUILD_PART = r"[0-9A-Za-z-]+"
_SEMVER = re.compile(
    rf"{_NUMBER}\.{_NUMBER}\.{_NUMBER}"
    rf"(?:-{_PRE_RELEASE_PART}(?:\.{_PRE_RELEASE_PART})*)?"
    rf"(?:\+{_BUILD_PART}(?:\.{_BUILD_PART})*)?"
)

_EXAMINED = "dependency version change"


def within_its_major_version(old: str, new: str) -> Found:
    """One problem unless the new major number equals the old one's."""
    old_major, new_major = _majors(old, new)
    problems = () if new_major == old_major else ("the new major number isn't the old one's",)
    return Found(1, _EXAMINED, problems)


def to_a_new_major_version(old: str, new: str) -> Found:
    """One problem unless the new major number is greater than the old one's."""
    old_major, new_major = _majors(old, new)
    problem = "the new major number isn't greater than the old one's"
    return Found(1, _EXAMINED, () if new_major > old_major else (problem,))


def _majors(old: str, new: str) -> tuple[int, int]:
    """Both major numbers. A version that isn't text is the caller's mistake: `ValueError`."""
    if type(old) is not str or type(new) is not str:
        raise ValueError("a dependency's old and new version must each be text")
    return _major(old, "old"), _major(new, "new")


def is_a_full_version(text: object) -> bool:
    """Whether `text` is text in SemVer 2.0.0's full form, and nothing more: the one parse of a
    version text that SDS has."""
    return type(text) is str and _SEMVER.fullmatch(text) is not None


def _major(text: str, which: str) -> int:
    unreadable = f"the {which} version isn't a full SemVer version"
    if not is_a_full_version(text):
        raise CouldntCheckError(unreadable)
    try:
        return int(text.partition(".")[0])
    except ValueError as error:  # Too many digits for `int`; its message names neither version.
        raise CouldntCheckError(unreadable) from error
