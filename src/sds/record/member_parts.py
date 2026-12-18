"""The entries that hold a member's parts: onboarding's first entry, and the client's directives and
version limits (D-102; rules 7, 11). Each is added through the record's one path and never changed.

`Onboarded` is onboarding's entry. It holds the member's GitHub repository, the landlord's name for
it, whether the member's footprint names npm, the commands it picks for a model to run, the
landlord's names for its databases, and, for an app that deploys, where the app is and reports
itself, and its migrations, if it has any to run: their databases are among its own (D-172). It
says how onboarding was done: until B7's onboarding asks exist, a person does it by hand, and the
entry names them. Its name is
`ONBOARDING`, so a member has one, and a second that differs is a conflict.

`DirectiveSet` is a directive for one declared kind of change, and `VersionLimitSet` a version limit
for one dependency; only a person at the client sets either. Each is named by its kind or its
dependency.

Each entry is checked as it's made, by the same checks the part it gives out makes, so an entry
the record holds always gives its part. A refusal names the fact that's wrong, never its value.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final

from sds.members_and_directives.directives import Directive
from sds.members_and_directives.footprint import (
    Databases,
    Deploys,
    DoesntDeploy,
    MakePart,
    Migrations,
    ReleasePart,
)
from sds.members_and_directives.kinds_of_change import KINDS_OF_CHANGE
from sds.members_and_directives.people import Client, Member
from sds.members_and_directives.version_limits import VersionLimit
from sds.modules.github.repository import Repository
from sds.orchestrator.actors import ActorKind
from sds.record.member_entries import MemberEntry

ONBOARDING: Final = "onboarding"
# A `Client` needs an identification method; an entry checks its part for a client it names only.
CHECKED_AT_ADD: Final = "the member's record, as an entry is made"


class HowOnboarded(Enum):
    BY_HAND = "by hand"


@dataclass(frozen=True, kw_only=True)
class AppAt:
    """Where the member's app is, for an app that deploys, as `footprint.Deploys` holds it."""

    app: str
    running_commit_host: str
    running_commit_path: str
    health_host: str
    health_path: str


@dataclass(frozen=True, kw_only=True)
class Onboarded(MemberEntry):
    """`deploys` is None for an app that doesn't deploy. `commands` and `databases` are in the
    member's order. `migrations` is None for a member with none to run; it's only for an app that
    deploys, on the member's own databases."""

    by_whom = frozenset({ActorKind.WARDEN})

    how: HowOnboarded
    owner: str
    repository: str
    resource: str
    npm: bool
    commands: tuple[str, ...] = ()
    databases: tuple[str, ...] = ()
    deploys: AppAt | None = None
    migrations: Migrations | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if type(self.how) is not HowOnboarded:
            raise ValueError("onboarding's entry says how it was done")
        if type(self.npm) is not bool:
            raise ValueError("onboarding's entry says whether the footprint names npm")
        if type(self.commands) is not tuple:
            raise ValueError("onboarding's entry holds its commands as a tuple")
        if self.deploys is not None and type(self.deploys) is not AppAt:
            raise ValueError("onboarding's entry holds where the app is, or nothing")
        self._check_migrations()
        self.github()
        member = _checked(self)
        self.release_part(member)
        self.make_part(member)
        self.databases_part(member)

    def _check_migrations(self) -> None:
        if self.migrations is None:
            return
        if type(self.migrations) is not Migrations:
            raise ValueError("onboarding's entry holds the member's migrations, or nothing")
        if self.deploys is None:
            raise ValueError("onboarding's entry holds migrations only for an app that deploys")
        if not set(self.migrations.databases) <= set(self.databases):
            raise ValueError("onboarding's entry runs migrations only on the member's databases")

    @property
    def name(self) -> str:
        return ONBOARDING

    def github(self) -> Repository:
        return Repository(self.owner, self.repository)

    def release_part(self, member: Member) -> ReleasePart:
        if self.deploys is None:
            return DoesntDeploy(member)
        at = self.deploys
        return Deploys(
            member=member,
            app=at.app,
            running_commit_host=at.running_commit_host,
            running_commit_path=at.running_commit_path,
            health_host=at.health_host,
            health_path=at.health_path,
        )

    def make_part(self, member: Member) -> MakePart:
        return MakePart(member, self.resource, commands=self.commands, migrations=self.migrations)

    def databases_part(self, member: Member) -> Databases:
        return Databases(member, self.databases)


@dataclass(frozen=True, kw_only=True)
class DirectiveSet(MemberEntry):
    """A directive for the declared kind of change `kind` names (rule 7)."""

    by_whom = frozenset({ActorKind.PERSON_AT_THE_CLIENT})

    kind: str

    def __post_init__(self) -> None:
        super().__post_init__()
        self.directive(_checked(self))

    @property
    def name(self) -> str:
        return self.kind

    def directive(self, member: Member) -> Directive:
        return Directive(member, self.kind, KINDS_OF_CHANGE)


@dataclass(frozen=True, kw_only=True)
class VersionLimitSet(MemberEntry):
    """A version limit: no version of `dependency` at or past `below` (D-137)."""

    by_whom = frozenset({ActorKind.PERSON_AT_THE_CLIENT})

    dependency: str
    below: str

    def __post_init__(self) -> None:
        super().__post_init__()
        self.limit(_checked(self))

    @property
    def name(self) -> str:
        return self.dependency

    def limit(self, member: Member) -> VersionLimit:
        return VersionLimit(member=member, dependency=self.dependency, below=self.below)


def _checked(entry: MemberEntry) -> Member:
    """The member the entry names, to check the entry's part against as it's made."""
    return Member(entry.member.name, Client(entry.member.client, CHECKED_AT_ADD))
