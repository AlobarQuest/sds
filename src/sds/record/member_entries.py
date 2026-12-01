"""The entries about a member that aren't tied to one piece of work (HQ decision D-102).

An entry is never changed. Its key is its kind, its member, and its name, so a second report of the
same fact adds nothing, and a different one under the same name is a conflict.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar, Self

from sds.members_and_directives.declared import require_a_name
from sds.members_and_directives.people import Member
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import ConflictError, check_time


@dataclass(frozen=True)
class MemberName:
    """A member as `Member` names it: its own name, with its client's name."""

    client: str
    name: str

    def __post_init__(self) -> None:
        require_a_name("a client", self.client)
        require_a_name("a member", self.name)

    @classmethod
    def of(cls, member: Member) -> Self:
        return cls(client=member.client.name, name=member.name)


@dataclass(frozen=True, kw_only=True)
class MemberEntry:
    """`at` isn't part of what an entry is: the same report sent again makes the same entry."""

    by_whom: ClassVar[frozenset[ActorKind]] = frozenset()

    member: MemberName
    by: Actor
    at: datetime = field(compare=False)

    def __post_init__(self) -> None:
        if type(self.member) is not MemberName:
            raise ValueError(f"an entry names its member, not {type(self.member).__name__}")
        if type(self.by) is not Actor:
            raise ValueError(f"an entry names an actor, not {type(self.by).__name__}")
        if self.by.kind not in self.by_whom:
            raise ValueError(f"{type(self).__name__} can't be by {self.by.kind.value}")
        check_time(self.at)

    @property
    def name(self) -> str:
        return ""


@dataclass(frozen=True, kw_only=True)
class Reported(MemberEntry):
    """A fact reported about the member, such as "a backup ran".

    `fact` is its own name. A fact that recurs has a new one each time, so the second night's
    backup isn't the first night's.
    """

    by_whom = frozenset(ActorKind)

    fact: str
    happened: str

    def __post_init__(self) -> None:
        super().__post_init__()
        for what, text in (("its name", self.fact), ("what happened", self.happened)):
            if type(text) is not str or not text.strip():
                raise ValueError(f"a reported fact says {what}")

    @property
    def name(self) -> str:
        return self.fact


def is_repeat(kept: Iterable[MemberEntry], entry: MemberEntry) -> bool:
    """Whether the record already holds this entry. A record asks this before it adds one."""
    for other in kept:
        if (type(other), other.member, other.name) != (type(entry), entry.member, entry.name):
            continue
        if other == entry:
            return True
        raise ConflictError(
            f"{entry.member.client}, {entry.member.name}: "
            f"another {type(entry).__name__} named {entry.name} is there"
        )
    return False
