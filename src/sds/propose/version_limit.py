"""Propose's check of a dependency update against the client's version limits (D-137, D-138).

The caller reads the member's limits and gives them here, so an unread store is the caller's
couldn't check, never this check's. A limit applies when it names the dependency exactly. The new
version is past it when its three numbers, ignoring any pre-release part, are equal to or greater
than the limit's: `6.0.0-rc.1` is past `6.0.0`. `Dependency` takes only a full version, so this
check passes or fails. No problem names a version or the dependency.
"""

from collections.abc import Iterable

from sds.checks.run_check import Found
from sds.members_and_directives.people import Member
from sds.members_and_directives.version_limits import VersionLimit
from sds.propose.dependency import Dependency
from sds.verify.major_version import release_numbers

_PAST = "the new version is past the client's version limit"


def check_version_limits(
    dependency: Dependency, member: Member, limits: Iterable[VersionLimit]
) -> Found:
    """One dependency update examined, and one problem for each applying limit it's past. The
    limits are read once through. A limit for another member is the caller's mistake:
    `ValueError`."""
    new = release_numbers(dependency.new, "new")
    problems: list[str] = []
    for limit in limits:
        if limit.member != member:
            raise ValueError("a version limit for another member was given")
        if limit.dependency == dependency.name and new >= release_numbers(
            limit.below, "version limit's"
        ):
            problems.append(_PAST)
    return Found(1, "dependency update", tuple(problems))
