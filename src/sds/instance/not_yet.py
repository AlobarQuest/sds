"""The outside parts nothing stores or answers yet, each a named later piece: the client's members
and their footprints, what's known of each (directives and house rules), their version limits, the
npm members and their locked versions, each member's GitHub repository, and the person's station.

Each reader answers couldn't check, as `Unread` or by raising `NotStoredYetError`, never "none":
a part that isn't stored is never read as empty. Work that needs one waits, and the runner raises
it (rule 21): the npm reporter's couldn't check is an alert, a stage that raises is an alert, and
work that waits is raised past its time limit. The person's station never replies, so a call to a
person, or to a module that isn't joined, waits for its time limit too.
"""

from collections.abc import Mapping, Sequence
from typing import Final, NoReturn

from sds.members_and_directives.coverage import Unread
from sds.orchestrator.calls import Asked, Reply
from sds.record.member_entries import MemberName

NOT_STORED: Final = "nothing stores it yet"


class NotStoredYetError(LookupError):
    """What was asked isn't stored anywhere yet."""


class NotStoredYet:
    """Meets the members' reader, `ReadsWhatsKnown`, `ReadsVersionLimits`, `ReadsReleaseParts`,
    `ReadsMakeParts`, `ReadsDatabases`, `NpmDependencies`, and `ReadsRepositories`, each answering
    couldn't check."""

    def members(self) -> Unread:
        return Unread(f"the client's members: {NOT_STORED}")

    def read(self, client: str, member: str) -> Unread:
        return Unread(f"what's known of the member: {NOT_STORED}")

    def limits(self, member: MemberName) -> NoReturn:
        raise NotStoredYetError(f"the member's version limits: {NOT_STORED}")

    def release_part(self, member: MemberName) -> NoReturn:
        raise NotStoredYetError(f"the member's footprint: {NOT_STORED}")

    def make_part(self, member: MemberName) -> NoReturn:
        raise NotStoredYetError(f"the member's footprint: {NOT_STORED}")

    def databases(self, member: MemberName) -> NoReturn:
        raise NotStoredYetError(f"the member's footprint: {NOT_STORED}")

    def npm_members(self) -> Sequence[MemberName]:
        raise NotStoredYetError(f"the members' footprints: {NOT_STORED}")

    def locked_versions(self, member: MemberName) -> Mapping[str, str]:
        raise NotStoredYetError(f"the member's locked versions: {NOT_STORED}")

    def repository_of(self, member: MemberName) -> NoReturn:
        raise NotStoredYetError(f"the member's repository: {NOT_STORED}")


class NoReplyYet:
    """The person's station, which nothing answers yet: every call waits."""

    def call(self, asked: Asked, /) -> Reply | None:
        return None
