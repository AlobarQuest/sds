"""Kinds of change, and a directive: a client's decision ahead of time that approves one."""

from dataclasses import InitVar, dataclass, field

from sds.members_and_directives.declared import Declared, require_a_name
from sds.members_and_directives.people import Member


@dataclass(frozen=True)
class KindOfChange:
    """Code declares each kind, in a `Declared` list."""

    name: str

    def __post_init__(self) -> None:
        require_a_name("a kind of change", self.name)


@dataclass(frozen=True)
class Directive:
    """Approves one declared kind of change, named exactly, for one member."""

    member: Member
    named: InitVar[str]
    kinds: InitVar[Declared[KindOfChange]]
    kind: KindOfChange = field(init=False)

    def __post_init__(self, named: str, kinds: Declared[KindOfChange]) -> None:
        if not isinstance(self.member, Member):
            raise ValueError("a directive is for a member")
        object.__setattr__(self, "kind", kinds.named(named))
