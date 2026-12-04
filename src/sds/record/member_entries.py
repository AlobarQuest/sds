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

    A fact may hold its kind of fact's name, `kind`, and its values: name and text pairs, held in
    the order of their names, so the same fact sent again is the same entry. A fact with no kind
    holds no values, and any actor may report it. A fact with a kind can start work, so only a
    module reports one (rule 22): a model never does, nor does a person. Whether the kind is
    declared, and its values are its kind's, is Intake's to check.
    """

    by_whom = frozenset(ActorKind)

    fact: str
    happened: str
    kind: str | None = None
    values: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        super().__post_init__()
        for what, text in (("its name", self.fact), ("what happened", self.happened)):
            if not _is_text(text):
                raise ValueError(f"a reported fact says {what}")
        if self.kind is None:
            if self.values != ():
                raise ValueError("a reported fact with no kind holds no values")
            return
        if not _is_text(self.kind):
            raise ValueError("a reported fact's kind is a name, or there's none")
        if self.by.kind is not ActorKind.MODULE:
            raise ValueError("a reported fact with a kind is by a module")
        object.__setattr__(self, "values", _in_order(self.values))

    @property
    def name(self) -> str:
        return self.fact


def _is_text(value: object) -> bool:
    return type(value) is str and bool(value.strip())


def _in_order(values: object) -> tuple[tuple[str, str], ...]:
    """The values in their names' order. Each is a pair of texts, and no name is there twice."""
    if type(values) is not tuple:
        raise ValueError("a reported fact's values are a tuple of pairs")
    for pair in values:
        if type(pair) is not tuple or len(pair) != 2 or not all(_is_text(each) for each in pair):
            raise ValueError("each of a reported fact's values is its name and its text")
    names = [name for name, _ in values]
    if len(set(names)) != len(names):
        raise ValueError("a reported fact names each of its values once")
    return tuple(sorted(values))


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
