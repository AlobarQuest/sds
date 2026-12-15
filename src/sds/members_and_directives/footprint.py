"""The footprint's Release part and its Make part (D-126, D-134, D-140, D-163).

The Release part says whether a member's app deploys, and how. The Make part names the member's
repository by the landlord's name for it, which a launch's ask names (D-163): every member starts as
a repository, so every member has one, and the Make part has one shape. The Make part also picks,
by name, which of the commands the npm toolchain module declares a model may run for the member
(D-166); the module, not the footprint, says what each runs.

An app that deploys has the landlord's name for it, which the deploy ask names (D-126), the host
and path where it reports its running commit, and the host and path where it answers its health
check (D-154), which onboarding requires of an app that deploys. Each name the landlord gives is
judged as the landlord caller judges it, and each host and path by the outbound guard's shapes, so
the deploy ask and the reads take them as they are; the guard still judges every request it sends.
An app that doesn't deploy has none of these, so no missing fact can read as "doesn't deploy".
Nothing here stores a footprint: a reader of a member's Release part or Make part is joined where
it's needed, and it raises when the part can't be read. No refusal repeats a value: it names the
fact that's wrong.
"""

import re
from dataclasses import KW_ONLY, dataclass
from typing import Protocol

from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.identity_and_secrets.outbound import HOST, PATH
from sds.members_and_directives.people import Member
from sds.modules.toolchain.npm_commands import NotDeclaredCommandsError, allowed_commands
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
    its health check at `health_host` and `health_path`."""

    member: Member
    app: str
    running_commit_host: str
    running_commit_path: str
    health_host: str
    health_path: str

    def __post_init__(self) -> None:
        _require_a_member(self.member)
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
class MakePart:
    """`repository` is the landlord's name for the member's repository, which a launch's ask names
    for the copy of the member's code put in (D-163). `commands` names, in order, the commands the
    npm toolchain module declares that the member picks for a model to run (D-166); none by
    default."""

    member: Member
    repository: str
    _: KW_ONLY
    commands: tuple[str, ...] = ()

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


class ReadsMakeParts(Protocol):
    def make_part(self, member: MemberName) -> tuple[Member, MakePart]:
        """The member, and its footprint's Make part. Raises when the footprint can't be read,
        including when none is kept for the member."""
        ...
