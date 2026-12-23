"""The footprint's Release part, its Make part, and its databases (D-126, D-134, D-140, D-163,
D-171, D-172).

The Release part says whether a member's app deploys, and how. The Make part names the member's
repository by the landlord's name for it, which a launch's ask names (D-163): every member starts as
a repository, so every member has one, and the Make part has one shape. The Make part also picks,
by name, which of the commands the npm toolchain module declares a model may run for the member
(D-166); the module, not the footprint, says what each runs. And it holds the member's migrations,
or none: the migration command the module declares that the member picks, the folder in the member
that holds its migrations, and the landlord's names for the databases they run on (D-172), so Make
states a database to migrate when a round changes a file in that folder.

An app that deploys has the landlord's name for it, which the deploy ask names (D-126), the host
and path where it reports its running commit, and the host and path where it answers its health
check (D-154), which onboarding requires of an app that deploys. Each name the landlord gives is
judged as the landlord caller judges it, and each host and path by the outbound guard's shapes, so
the deploy ask and the reads take them as they are; the guard still judges every request it sends.
An app that doesn't deploy has none of these, so no missing fact can read as "doesn't deploy".
The footprint's databases name each of the member's databases by the landlord's name for it, which
the backup ask names (D-171); a member may have none. Nothing here stores a footprint: a reader of a
member's Release part, Make part, or databases is joined where it's needed, and it raises when the
part can't be read. No refusal repeats a value: it names the
fact that's wrong.
"""

import re
from dataclasses import KW_ONLY, dataclass
from typing import Protocol

from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.identity_and_secrets.outbound import HOST, PATH
from sds.members_and_directives.people import Member
from sds.members_and_directives.readiness import ReadyFor
from sds.modules.toolchain.npm_commands import (
    NotDeclaredCommandsError,
    allowed_commands,
    migration_command,
)
from sds.propose.what_it_may_touch import check_path
from sds.record.member_entries import MemberName


def _require_a_member(member: object) -> None:
    if not isinstance(member, Member):
        raise ValueError("a footprint's Release part is for a member")


def _fits(shape: re.Pattern[str], text: object) -> bool:
    return isinstance(text, str) and shape.fullmatch(text) is not None


@dataclass(frozen=True, kw_only=True)
class Deploys:
    """The member's app runs from its default branch: `app` is the landlord's name for it, and the
    app reports its running commit at `running_commit_host` and `running_commit_path`, and answers
    its health check at `health_host` and `health_path`.

    `off` names the member's features that are off in the onboarding in force, which Release reads
    before it merges, sets, migrates, or deploys. A rollback never asks it (house rule 3).
    `not_deployed_yet` is whether the app onboarding created had nothing to read at its addresses
    when that onboarding was approved, and Release hasn't deployed it since, so a health read can't
    pass yet."""

    member: Member
    app: str
    running_commit_host: str
    running_commit_path: str
    health_host: str
    health_path: str
    off: tuple[ReadyFor, ...] = ()
    not_deployed_yet: bool = False

    def __post_init__(self) -> None:
        _require_a_member(self.member)
        if type(self.off) is not tuple or not all(type(each) is ReadyFor for each in self.off):
            raise ValueError("a footprint's Release part names the features off")
        if type(self.not_deployed_yet) is not bool:
            raise ValueError("a footprint's app was deployed when it was onboarded, or not yet")
        if not is_a_name(self.app):
            raise ValueError("a footprint's app isn't a name the landlord gives")
        if not _fits(HOST, self.running_commit_host):
            raise ValueError("a footprint's running commit host isn't a host")
        if not _fits(PATH, self.running_commit_path):
            raise ValueError("a footprint's running commit path isn't a path")
        if not _fits(HOST, self.health_host):
            raise ValueError("a footprint's health host isn't a host")
        if not _fits(PATH, self.health_path):
            raise ValueError("a footprint's health path isn't a path")


@dataclass(frozen=True)
class DoesntDeploy:
    """The member's app doesn't run from its default branch, so Release asks for no deploy."""

    member: Member

    def __post_init__(self) -> None:
        _require_a_member(self.member)


ReleasePart = Deploys | DoesntDeploy


class ReadsReleaseParts(Protocol):
    def release_part(self, member: MemberName) -> tuple[Member, ReleasePart]:
        """The member, and its footprint's Release part. Raises when the footprint can't be read,
        including when none is kept for the member: a member with no footprint kept is unread,
        never one that doesn't deploy."""
        ...


@dataclass(frozen=True)
class Migrations:
    """`command` names the migration command the npm toolchain module declares, `path` the folder in
    the member, from its root, that holds the migrations, and `databases` the landlord's names for
    each database they run on, each once, at least one."""

    command: str
    path: str
    databases: tuple[str, ...]

    def __post_init__(self) -> None:
        try:
            migration_command(self.command)
        except NotDeclaredCommandsError as error:
            # Not swallowed: raised in the footprint's words, which repeat no pick either.
            raise ValueError(
                "a footprint's migration command isn't one the npm module declares"
            ) from error
        if type(self.path) is not str or not self.path:
            raise ValueError("a footprint's migrations folder isn't a path")
        try:
            check_path(self.path, "a footprint's migrations folder")
        except ValueError as error:
            # Not swallowed: `check_path` names the part and never repeats the path.
            raise ValueError(str(error)) from None
        if type(self.databases) is not tuple or not self.databases:
            raise ValueError("a footprint's migrations run on at least one database")
        if not all(is_a_name(name) for name in self.databases):
            raise ValueError("a footprint's migrations databases aren't names the landlord gives")
        if len(set(self.databases)) != len(self.databases):
            raise ValueError("a footprint's migrations name each database once")

    def holds(self, path: str) -> bool:
        """Whether `path`, from the member's root, is a file in the migrations folder. A path
        `check_path` refuses, such as one with a `.` or `..` segment, is held by no folder."""
        try:
            check_path(path, "a changed file's path")
        except ValueError:
            # Not swallowed: a path that names no file in the member is in no folder, which False
            # says; Verify still checks the path against what the approved version may touch.
            return False
        return path.startswith(f"{self.path}/")


@dataclass(frozen=True)
class MakePart:
    """`repository` is the landlord's name for the member's repository, which a launch's ask names
    for the copy of the member's code put in (D-163). `commands` names, in order, the commands the
    npm toolchain module declares that the member picks for a model to run (D-166); none by
    default. `migrations` are the member's migrations, or None for a member with none to run
    (D-172)."""

    member: Member
    repository: str
    _: KW_ONLY
    commands: tuple[str, ...] = ()
    migrations: Migrations | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.member, Member):
            raise ValueError("a footprint's Make part is for a member")
        if not is_a_name(self.repository):
            raise ValueError("a footprint's repository isn't a name the landlord gives")
        try:
            allowed_commands(self.commands)
        except NotDeclaredCommandsError as error:
            # Not swallowed: raised in the footprint's words, which repeat no pick either.
            raise ValueError(
                "a footprint's commands aren't distinct names the npm module declares"
            ) from error
        if self.migrations is not None and type(self.migrations) is not Migrations:
            raise ValueError("a footprint's migrations are its migrations, or none")


class ReadsMakeParts(Protocol):
    def make_part(self, member: MemberName) -> tuple[Member, MakePart]:
        """The member, and its footprint's Make part. Raises when the footprint can't be read,
        including when none is kept for the member."""
        ...


@dataclass(frozen=True)
class Databases:
    """`names` are the landlord's names for the member's databases, each once, in the member's
    order; none for a member with no database. `not_ready` are those of them that aren't ready to be
    backed up."""

    member: Member
    names: tuple[str, ...] = ()
    not_ready: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.member, Member):
            raise ValueError("a footprint's databases are a member's")
        if type(self.names) is not tuple or not all(is_a_name(name) for name in self.names):
            raise ValueError("a footprint's databases aren't names the landlord gives")
        if len(set(self.names)) != len(self.names):
            raise ValueError("a footprint names each of its databases once")
        if type(self.not_ready) is not tuple or not set(self.not_ready) <= set(self.names):
            raise ValueError("a footprint's databases not ready are among its databases")

    @property
    def ready(self) -> tuple[str, ...]:
        return tuple(name for name in self.names if name not in self.not_ready)


class ReadsDatabases(Protocol):
    def databases(self, member: MemberName) -> tuple[Member, Databases]:
        """The member, and its footprint's databases. Raises when the footprint can't be read,
        including when none is kept for the member: a member with no footprint kept is unread,
        never one with no database."""
        ...
