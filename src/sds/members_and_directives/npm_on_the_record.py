"""The npm members, and each one's locked versions at its default branch (D-130; rules 23, 30).

Meets `sds.intake.npm_updates.NpmDependencies`. The npm members are those whose onboarding entry
says their footprint names npm (`MembersOnTheRecord`), which says too whether Update is on for one.
A member's locked versions are read through the GitHub module's reader, on a short-lived token for
the member's repository asked of the secret store module at each read, and kept nowhere: its default
branch's head, the manifest at that commit for its direct dependencies' names and why the toolchain
module doesn't update any it refuses, then the lock file at that commit, once, for their versions.
Each is checked as it arrives: a commit, a manifest of the shape npm reads, and a lock file whose
entry for each direct dependency holds version text. Anything else, and no token, raises
`LockedVersionsUnreadError`, which never repeats what GitHub sent. The versions are read whole, so a
direct dependency with no version locked at the top of `node_modules`, such as a `file:` link,
makes the member's read couldn't check.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Final

from sds.checks.run_check import CouldntCheckError
from sds.identity_and_secrets.outbound import Outbound
from sds.members_and_directives.feature_in_force import FeatureInForce
from sds.members_and_directives.on_the_record import MembersOnTheRecord
from sds.members_and_directives.readiness import ReadyFor
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.reader import GitHubReader
from sds.modules.github.repository_token import NO_TOKEN, GitHubTokens, RepositoryToken
from sds.modules.toolchain.npm import Locked, direct_dependencies, refusals
from sds.record.member_entries import MemberName

NOT_READ: Final = "the member's locked versions couldn't be read"
NOT_NPMS: Final = "the manifest names a dependency whose name isn't in npm's form"


class LockedVersionsUnreadError(LookupError):
    """The member's locked versions couldn't be read. The message holds nothing GitHub sent."""


class NpmOnTheRecord:
    def __init__(
        self,
        members: MembersOnTheRecord,
        tokens: GitHubTokens,
        outbound: Outbound,
        clock: Callable[[], datetime],
        *,
        timeout: float,
    ) -> None:
        self._members = members
        self._tokens = tokens
        self._outbound = outbound
        self._clock = clock
        self._timeout = timeout

    def npm_members(self) -> tuple[MemberName, ...]:
        return self._members.npm_members()

    def update(self, member: MemberName) -> FeatureInForce:
        return self._members.feature(member, ReadyFor.UPDATE)

    def locked_versions(self, member: MemberName) -> dict[str, Locked]:
        found = self._members.repository_of(member)
        token = RepositoryToken(
            member.name, found.repository, found.resource, self._tokens, self._clock
        ).token()
        if token is None:
            raise LockedVersionsUnreadError(f"{NOT_READ}: {NO_TOKEN}")
        reader = GitHubReader(found.repository, token, self._outbound, timeout=self._timeout)
        head = _value(reader.default_branch_head())
        try:
            manifest = _value(reader.manifest_text(head))
            refused = refusals(manifest)
            versions = _value(reader.locked_versions(head, direct_dependencies(manifest)))
            return {name: Locked(each, refused.get(name)) for name, each in versions.items()}
        except CouldntCheckError as error:
            # Not swallowed: raised as unread, with the manifest's fixed reason.
            raise LockedVersionsUnreadError(f"{NOT_READ}: {error}") from None
        except ValueError:
            # Not swallowed: raised as unread. The reader refuses a name that isn't npm's in words
            # that don't repeat it.
            raise LockedVersionsUnreadError(f"{NOT_READ}: {NOT_NPMS}") from None


def _value[T](answer: GitHubAnswer[T]) -> T:
    """The read's value, or unread: not there, or couldn't check with the reader's reason, which
    names what was read and never what GitHub sent."""
    if answer.answer is Read.THE_ANSWER and answer.value is not None:
        return answer.value
    why = answer.reason if answer.answer is Read.COULDNT_CHECK else answer.answer.value
    raise LockedVersionsUnreadError(f"{NOT_READ}: {answer.asked}: {why}")
