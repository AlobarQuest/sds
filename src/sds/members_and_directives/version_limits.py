"""A version limit: the client's, for one member and one dependency (D-137, D-138).

SDS proposes no version of that dependency at or past the version it names. That version is a
release version, read by Verify's one parse of a version text, `sds.verify.major_version`, which
imports only `sds.checks`, so this import makes no cycle. Nothing here stores a limit: a reader of
the member's limits is joined where they're needed, and it raises when they can't be read. No
refusal repeats a value: it names the member, the dependency, or the version to stay below.
"""

from dataclasses import dataclass
from typing import Protocol

from sds.members_and_directives.declared import require_a_name
from sds.members_and_directives.people import Member
from sds.record.member_entries import MemberName
from sds.verify.major_version import is_a_release_version


@dataclass(frozen=True, kw_only=True)
class VersionLimit:
    """`dependency` is matched by its exact name; `below` is the release version to stay below."""

    member: Member
    dependency: str
    below: str

    def __post_init__(self) -> None:
        if not isinstance(self.member, Member):
            raise ValueError("a version limit is for a member")
        require_a_name("a version limit's dependency", self.dependency)
        if not is_a_release_version(self.below):
            raise ValueError("a version limit's version to stay below isn't a release version")


class ReadsVersionLimits(Protocol):
    def limits(self, member: MemberName) -> tuple[Member, tuple[VersionLimit, ...]]:
        """The member, and every version limit the client set for it. Raises when they can't be
        read, as the member's record does."""
        ...
