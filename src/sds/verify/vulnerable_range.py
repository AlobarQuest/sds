"""A vulnerable range, as npm's advisory data gives it, and whether a version is in it (house rule
7). Verify's kind check for house rule 7's patch reads it, and so does the npm registry module, which
finds the fix with it.

The range comes from the registry, from outside SDS (rule 30), so only a narrow form of npm's range
is read: comparator sets joined by ` || `, each one or more comparators split by one space, each an
operator (`<`, `<=`, `>`, `>=`, `=`, or none, which is `=`) and a full SemVer version; or `*`
alone, every version. Anything else, such as `^1.2.0` or `1.x`, is couldn't check, in fixed words
that never repeat the text. A version is in the range when it meets every comparator of one set, by
SemVer's precedence (`major_version`). npm leaves a pre-release out of a set unless a comparator in
it names the same three numbers; here it's in, so a pre-release is never reported safe that npm's
audit would call vulnerable.
"""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Final

from sds.checks.run_check import CouldntCheckError
from sds.verify.major_version import is_a_full_version, is_a_release_version, is_later

NOT_READ: Final = "the vulnerable range isn't in the form SDS reads"
_COMPARATOR: Final = re.compile(r"(<=|>=|<|>|=)?(\S+)")
_HOLDS: Final[dict[str, Callable[[str, str], bool]]] = {
    "<": lambda version, bound: is_later(version, bound),
    "<=": lambda version, bound: not is_later(bound, version),
    ">": lambda version, bound: is_later(bound, version),
    ">=": lambda version, bound: not is_later(version, bound),
    "=": lambda version, bound: not is_later(version, bound) and not is_later(bound, version),
}

type _Set = tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class VulnerableRange:
    """Its comparator sets, each a tuple of an operator and a version. `read_range` makes one."""

    sets: tuple[_Set, ...]

    def holds(self, version: str) -> bool:
        """Whether `version` is in the range. A version that isn't SemVer's is couldn't check."""
        if not is_a_full_version(version):
            raise CouldntCheckError("the version to compare with the range isn't a full version")
        return any(
            all(_HOLDS[operator](version, bound) for operator, bound in each) for each in self.sets
        )


def read_range(text: object) -> VulnerableRange:
    """The range `text` gives, or couldn't check when it isn't in the form read."""
    if type(text) is not str:
        raise CouldntCheckError(NOT_READ)
    if text == "*":
        return VulnerableRange(((),))
    return VulnerableRange(tuple(_set(part) for part in text.split(" || ")))


def _set(text: str) -> _Set:
    comparators = []
    for part in text.split(" "):
        matched = _COMPARATOR.fullmatch(part)
        if matched is None or not is_a_full_version(matched[2]):
            raise CouldntCheckError(NOT_READ)
        comparators.append((matched[1] or "=", matched[2]))
    return tuple(comparators)


def lowest_fix(
    installed: str, published: Iterable[str], vulnerable: VulnerableRange
) -> str | None:
    """The lowest published release version later than `installed` and outside the range, across a
    major version if that's the only fix; None when none is. A published version that isn't a
    release version, such as a pre-release, is never the fix."""
    fixes = [
        version
        for version in published
        if is_a_release_version(version)
        and is_later(installed, version)
        and not vulnerable.holds(version)
    ]
    lowest = None
    for version in fixes:
        if lowest is None or is_later(version, lowest):
            lowest = version
    return lowest
