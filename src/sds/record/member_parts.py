"""The entries that hold a member's parts: onboarding's first entry, the client's directives and
version limits, and the Warden's switch of a house rule (D-102; rules 7, 8, 11). Each is added
through the record's one path and never changed.

`Onboarded` is onboarding's entry. It holds the member's footprint (`FootprintEntry`): its GitHub
repository, the landlord's name for it, whether the footprint names npm, the commands it picks for a
model to run, the landlord's names for its databases, and, for an app that deploys, where the app is
and reports itself, and its migrations, if it has any to run: their databases are among its own
(D-172). It says how onboarding was done, and names the Warden who did it: by the onboarding
command, which also names the features that are on for the member (D-174), or, for an entry kept
from before the command, by hand, which names none on. Its name is `ONBOARDING`, so a member has
one, and a second that differs is a conflict. The record adds it only once the client has approved
its footprint (D-174; `sds.record.onboarding_approval`). An onboarding the client approves after it
is in force in its place (`sds.record.onboarding_in_force`).

`DirectiveSet` is a directive for one declared kind of change, and `VersionLimitSet` a version limit
for one dependency; only a person at the client sets either. Each is named by its kind or its
dependency, so a member has one for each, which is its subject's first change.

Each later change is an entry of its own (rule 28), a `Change`: `DirectiveChanged` turns a directive
on or off, and `VersionLimitChanged` sets a version limit or removes it, each only by a person at
the client; `HouseRuleSwitched` turns house rule 4 or 5 off or on for the member, only by the
Warden. A change is named by its subject and its number, counted from 1 for each subject, an entry
of the first two kinds included: whoever makes a change counts, since the record checks no number
but for a change of the same kind that has it. So the same change sent twice is one entry, and two
that differ and have one number conflict. `sds.record.changes_in_force` says which is in force.

Each entry is checked as it's made, by the same checks the part it gives out makes, so an entry
the record holds always gives its part. A refusal names the fact that's wrong, never its value.
"""

from dataclasses import asdict, dataclass, fields
from enum import Enum
from typing import Final

from sds.members_and_directives.declared import require_a_name
from sds.members_and_directives.directives import Directive
from sds.members_and_directives.footprint import (
    Databases,
    Deploys,
    DoesntDeploy,
    MakePart,
    Migrations,
    ReleasePart,
)
from sds.members_and_directives.house_rules import TurnedOff
from sds.members_and_directives.kinds_of_change import KINDS_OF_CHANGE
from sds.members_and_directives.people import Client, Member
from sds.members_and_directives.readiness import ReadyFor
from sds.members_and_directives.version_limits import VersionLimit
from sds.modules.github.repository import Repository
from sds.orchestrator.actors import ActorKind
from sds.record.member_entries import MemberEntry

ONBOARDING: Final = "onboarding"
# A `Client` needs an identification method; an entry checks its part for a client it names only.
CHECKED_AT_ADD: Final = "the member's record, as an entry is made"
# What stands between a change's subject and its number, in its name.
_NUMBERED: Final = ", change "


class HowOnboarded(Enum):
    BY_THE_COMMAND = "by the onboarding command"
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
class FootprintEntry(MemberEntry):
    """What onboarding's entry and an onboarding proposed both hold: the member's footprint.

    `deploys` is None for an app that doesn't deploy. `commands` and `databases` are in the
    member's order. `migrations` is None for a member with none to run; it's only for an app that
    deploys, on the member's own databases."""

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
        if type(self.npm) is not bool:
            raise ValueError("the footprint says whether it names npm")
        if type(self.commands) is not tuple:
            raise ValueError("the footprint holds its commands as a tuple")
        if self.deploys is not None and type(self.deploys) is not AppAt:
            raise ValueError("the footprint holds where the app is, or nothing")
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
            raise ValueError("the footprint holds the member's migrations, or nothing")
        if self.deploys is None:
            raise ValueError("the footprint holds migrations only for an app that deploys")
        if not set(self.migrations.databases) <= set(self.databases):
            raise ValueError("the footprint runs migrations only on the member's databases")

    def footprint(self) -> dict[str, object]:
        """The footprint as stored content, with each of `onboarding_proposal.FOOTPRINT_PARTS`."""
        at, migrations = self.deploys, self.migrations
        return {
            "owner": self.owner,
            "repository": self.repository,
            "resource": self.resource,
            "npm": self.npm,
            "commands": list(self.commands),
            "databases": list(self.databases),
            "deploys": None if at is None else asdict(at),
            "migrations": None
            if migrations is None
            else {
                "command": migrations.command,
                "path": migrations.path,
                "databases": list(migrations.databases),
            },
        }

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


# The footprint's fields, by name, which an onboarding proposed copies from onboarding's entry.
FOOTPRINT_FIELDS: Final = tuple(
    each.name for each in fields(FootprintEntry) if each.name not in {"member", "by", "at"}
)


@dataclass(frozen=True, kw_only=True)
class Onboarded(FootprintEntry):
    """Onboarding's entry: the footprint, how onboarding was done, and the features on for the
    member, each once, in `ReadyFor`'s order. The record adds it only once the client has approved
    that footprint (`sds.record.onboarding_approval`)."""

    by_whom = frozenset({ActorKind.WARDEN})

    how: HowOnboarded
    features: tuple[ReadyFor, ...] = ()

    def __post_init__(self) -> None:
        if type(self.how) is not HowOnboarded:
            raise ValueError("onboarding's entry says how it was done")
        order = list(ReadyFor)
        if type(self.features) is not tuple or not all(
            type(each) is ReadyFor for each in self.features
        ):
            raise ValueError("onboarding's entry names the features on as a tuple of features")
        if list(self.features) != sorted(set(self.features), key=order.index):
            raise ValueError("onboarding's entry names each feature on once, in their order")
        if self.how is HowOnboarded.BY_HAND and self.features:
            raise ValueError("onboarding done by hand names no feature on")
        super().__post_init__()

    @property
    def name(self) -> str:
        return ONBOARDING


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


@dataclass(frozen=True, kw_only=True)
class Change(MemberEntry):
    """A change to one subject for the member: change `number` of it. `subject` is its text in the
    entry's name."""

    number: int

    def __post_init__(self) -> None:
        super().__post_init__()
        if type(self.number) is not int or self.number < 1:
            raise ValueError("a change is numbered from 1")

    @property
    def subject(self) -> str:
        raise NotImplementedError

    @property
    def name(self) -> str:
        return f"{self.subject}{_NUMBERED}{self.number}"


def subject_and_number(name: str) -> tuple[str, int]:
    """The two that make a change's name. Raises `ValueError` for a name with no number."""
    subject, _, number = name.rpartition(_NUMBERED)
    return subject, int(number)


@dataclass(frozen=True, kw_only=True)
class DirectiveChanged(Change):
    """The directive for the declared kind of change `kind` names, turned on or off (rule 7)."""

    by_whom = frozenset({ActorKind.PERSON_AT_THE_CLIENT})

    kind: str
    on: bool

    def __post_init__(self) -> None:
        super().__post_init__()
        _check_on(self.on)
        self.directive(_checked(self))

    @property
    def subject(self) -> str:
        return self.kind

    def directive(self, member: Member) -> Directive:
        return Directive(member, self.kind, KINDS_OF_CHANGE)


@dataclass(frozen=True, kw_only=True)
class VersionLimitChanged(Change):
    """The version limit of `dependency`: no version at or past `below`, or no limit when it's
    None (D-137)."""

    by_whom = frozenset({ActorKind.PERSON_AT_THE_CLIENT})

    dependency: str
    below: str | None

    def __post_init__(self) -> None:
        super().__post_init__()
        require_a_name("a version limit's dependency", self.dependency)
        self.limit(_checked(self))

    @property
    def subject(self) -> str:
        return self.dependency

    def limit(self, member: Member) -> VersionLimit | None:
        if self.below is None:
            return None
        return VersionLimit(member=member, dependency=self.dependency, below=self.below)


@dataclass(frozen=True, kw_only=True)
class HouseRuleSwitched(Change):
    """House rule `rule` turned off for the member, or on again, and why. Only one that can be
    turned off is ever switched (`house_rules.TurnedOff`)."""

    by_whom = frozenset({ActorKind.WARDEN})

    rule: int
    on: bool
    reason: str

    def __post_init__(self) -> None:
        super().__post_init__()
        _check_on(self.on)
        # It refuses a rule that isn't one, or that can't be turned off.
        TurnedOff(_checked(self), self.rule)
        if type(self.reason) is not str or not self.reason.strip():
            raise ValueError("a house rule's switch says why")

    @property
    def subject(self) -> str:
        return str(self.rule)


def _check_on(on: object) -> None:
    if type(on) is not bool:
        raise ValueError("a switch is on or off")


def _checked(entry: MemberEntry) -> Member:
    """The member the entry names, to check the entry's part against as it's made."""
    return Member(entry.member.name, Client(entry.member.client, CHECKED_AT_ADD))
