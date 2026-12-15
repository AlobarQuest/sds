"""A module's station for the member a work is for, built at each call (D-130; rules 25, 26).

The GitHub and toolchain modules' stations each act on one member's repository, which a call's ask
doesn't name: the station's `RepositoryToken` does. A client has many members, so the wiring
registers an `EachMembersStation` for each of those modules. At each call it reads the member the
work's first entry in the record names, asks `ReadsRepositories` for that member's GitHub
repository and the landlord's name for it, builds the module's station for that repository, and
gives back that station's reply. The token is asked of the secret store station (`tokens`), never
of the landlord caller.

A work with no first entry raises `LookupError`, and so does the reader for a member whose
repository isn't kept, before anything is built or sent; a reader's answer of another shape raises
`ValueError`. The conveyor raises it and the runner alerts it (rule 21); it's never read as passed.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sds.modules.github.repository import Repository
from sds.modules.github.repository_token import GitHubTokens, RepositoryToken
from sds.orchestrator.calls import Asked, Reply
from sds.orchestrator.place import first_entry
from sds.orchestrator.record import Record
from sds.orchestrator.stations import Station
from sds.record.member_entries import MemberName


@dataclass(frozen=True)
class MemberRepository:
    """A member's GitHub repository, and the landlord's name for it (D-126)."""

    repository: Repository
    resource: str


class ReadsRepositories(Protocol):
    def repository_of(self, member: MemberName) -> MemberRepository:
        """The member's repository. Raises when it can't be read, including when none is kept."""
        ...


class EachMembersStation:
    def __init__(
        self,
        build: Callable[[RepositoryToken], Station],
        record: Record,
        repositories: ReadsRepositories,
        tokens: GitHubTokens,
        clock: Callable[[], datetime],
    ) -> None:
        self._build = build
        self._record = record
        self._repositories = repositories
        self._tokens = tokens
        self._clock = clock

    def call(self, asked: Asked, /) -> Reply | None:
        """The reply of the module's station built for the work's member."""
        first = first_entry(asked.work, self._record.entries(asked.work))
        if first is None:
            raise LookupError("the work has no first entry naming its member")
        member = MemberName(client=first.client, name=first.member)
        found = self._repositories.repository_of(member)
        if type(found) is not MemberRepository:
            raise ValueError("the member's repository isn't a `MemberRepository`")
        token = RepositoryToken(
            member.name, found.repository, found.resource, self._tokens, self._clock
        )
        return self._build(token).call(asked)
