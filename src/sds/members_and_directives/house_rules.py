"""The house rules: App Wardens' decisions in advance, for every member. This is their one home."""

from dataclasses import dataclass

from sds.members_and_directives.people import Member


@dataclass(frozen=True)
class HouseRule:
    number: int
    text: str
    can_be_turned_off: bool = False


HOUSE_RULES = (
    HouseRule(
        1,
        "An exposed credential that SDS can change on its own is rotated. Rotation completes as "
        "close to instant as possible.",
    ),
    HouseRule(
        2,
        "A credential SDS makes for itself is rotated on a schedule, and whenever the Warden asks.",
    ),
    HouseRule(3, "A release that fails its checks once it's live is rolled back, and held."),
    HouseRule(
        4,
        "A member's app that's down by accident is restarted. An app that's down by design, plan, "
        "or decision isn't.",
        can_be_turned_off=True,
    ),
    HouseRule(5, "A member is backed up at least nightly.", can_be_turned_off=True),
    HouseRule(6, "Work that fails leaves the member as it was."),
    HouseRule(
        7,
        "A security patch is applied, whether or not the client has an update directive. It's "
        "limited to a patch that fixes a known vulnerability and passes the member's checks.",
    ),
)


# The numbers of the house rules that can be turned off for a member.
CAN_BE_TURNED_OFF = tuple(rule.number for rule in HOUSE_RULES if rule.can_be_turned_off)


@dataclass(frozen=True)
class TurnedOff:
    """House rule 4 or 5, turned off for one member. Any other house rule is always on."""

    member: Member
    number: int

    def __post_init__(self) -> None:
        if not isinstance(self.member, Member):
            raise ValueError("a house rule is turned off for a member")
        rule = next((r for r in HOUSE_RULES if _same_number(r.number, self.number)), None)
        if rule is None:
            raise ValueError(f"{self.number!r} isn't a house rule")
        if not rule.can_be_turned_off:
            raise ValueError(f"house rule {rule.number} can't be turned off")


def _same_number(number: int, given: object) -> bool:
    """`True` and `4.0` aren't house rule numbers, though Python counts them equal to 1 and 4."""
    return type(given) is int and given == number
