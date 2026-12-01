"""A grant: a client's ticket to use an optional feature for one member."""

from dataclasses import InitVar, dataclass, field

from sds.members_and_directives.declared import Declared
from sds.members_and_directives.features import Feature
from sds.members_and_directives.people import Member


@dataclass(frozen=True)
class Grant:
    """Made from a feature's name and the declared features, so both refusals have one path."""

    member: Member
    named: InitVar[str]
    features: InitVar[Declared[Feature]]
    feature: Feature = field(init=False)

    def __post_init__(self, named: str, features: Declared[Feature]) -> None:
        if not isinstance(self.member, Member):
            raise ValueError("a grant is for a member")
        feature = features.named(named)
        if feature.mandatory:
            raise ValueError(f"{named!r} is mandatory, so it takes no grant")
        object.__setattr__(self, "feature", feature)
