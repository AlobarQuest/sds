"""Verify's comparisons of a dependency's old and new version: by major number (D-122), and
whether the new one is later (D-123). Whether two versions have the same precedence, for a hold
(D-159), is read by the same parse.

A version text comes from a member's files, from outside SDS (rule 30), so only SemVer 2.0.0's full
form is read: anything else is couldn't check. The two major-number comparisons read pre-release
and build parts but don't compare them; whether one version is later, or two have the same
precedence, compares the pre-release part too. A version limit is a release version, the three
numbers alone, which `is_a_release_version` reads; `release_numbers` gives any full version's three
numbers, to compare with a limit's. No reason here repeats a version text or any part of one: it
names the old or the new, or the first or the second.
"""

import re

from sds.checks.run_check import CouldntCheckError, Found

_NUMBER = r"(?:0|[1-9][0-9]*)"
_PRE_RELEASE_PART = r"(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
_BUILD_PART = r"[0-9A-Za-z-]+"
_THREE_NUMBERS = rf"{_NUMBER}\.{_NUMBER}\.{_NUMBER}"
_RELEASE = re.compile(_THREE_NUMBERS)
_SEMVER = re.compile(
    _THREE_NUMBERS + rf"(?:-{_PRE_RELEASE_PART}(?:\.{_PRE_RELEASE_PART})*)?"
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
    _both_text(old, new)
    return _major(old, "old"), _major(new, "new")


def is_later(old: str, new: str) -> bool:
    """Whether `new` has higher precedence than `old`, by SemVer 2.0.0's section 11:
    https://semver.org/spec/v2.0.0.html#spec-item-11. Equal precedence isn't later, and build
    parts are ignored, so two versions that differ only there are equal."""
    _both_text(old, new)
    return _precedence(new, "new") > _precedence(old, "old")


def same_precedence(a: str, b: str) -> bool:
    """Whether `a` and `b` have equal precedence, by SemVer 2.0.0's section 11: equal release
    numbers and equal pre-release parts, with build parts ignored (D-159). A text that isn't a full
    version is couldn't check."""
    return _precedence(a, "first") == _precedence(b, "second")


type _Number = tuple[int, str]
type _Identifier = tuple[int, int, str]


def _precedence(
    text: str, which: str
) -> tuple[tuple[_Number, ...], tuple[int, tuple[_Identifier, ...]]]:
    """What orders `text`: its three numbers, then a release above any of its pre-releases, whose
    identifiers compare one by one, a longer set higher when all before are equal."""
    numbers = release_numbers(text, which)
    pre_release = text.partition("+")[0].partition("-")[2]
    if not pre_release:
        return numbers, (1, ())
    return numbers, (0, tuple(_identifier(part) for part in pre_release.split(".")))


def release_numbers(text: object, which: str) -> tuple[_Number, _Number, _Number]:
    """The major, minor, and patch numbers of a full version, ignoring its pre-release and build
    parts, ordered as numbers, major first. A text that isn't a full version is couldn't check,
    naming `which` version it is."""
    if type(text) is not str or not is_a_full_version(text):
        raise CouldntCheckError(f"the {which} version isn't a full SemVer version")
    major, minor, patch = text.partition("+")[0].partition("-")[0].split(".")
    return _numeric(major), _numeric(minor), _numeric(patch)


def _numeric(digits: str) -> _Number:
    """A number with no leading zero, ordered by its length and then its digits, as `int` would
    order it, at any length."""
    return len(digits), digits


def _identifier(part: str) -> _Identifier:
    """A numeric identifier is lower than any other; numbers compare numerically, the others in
    ASCII order."""
    if part.isdigit():
        return 0, *_numeric(part)
    return 1, 0, part


def _both_text(old: object, new: object) -> None:
    if type(old) is not str or type(new) is not str:
        raise ValueError("a dependency's old and new version must each be text")


def is_a_full_version(text: object) -> bool:
    """Whether `text` is text in SemVer 2.0.0's full form, and nothing more: the one parse of a
    version text that SDS has."""
    return type(text) is str and _SEMVER.fullmatch(text) is not None


def is_a_release_version(text: object) -> bool:
    """Whether `text` is text holding SemVer 2.0.0's three numbers and nothing more: no
    pre-release part and no build part."""
    return type(text) is str and _RELEASE.fullmatch(text) is not None


def _major(text: str, which: str) -> int:
    unreadable = f"the {which} version isn't a full SemVer version"
    if not is_a_full_version(text):
        raise CouldntCheckError(unreadable)
    try:
        return int(text.partition(".")[0])
    except ValueError as error:  # Too many digits for `int`; its message names neither version.
        raise CouldntCheckError(unreadable) from error
