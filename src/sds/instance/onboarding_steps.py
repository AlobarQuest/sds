"""What the instance says of where one member's onboarding stands: the contract between
`sds-show-onboarding`, which prints it, and `deploy/server/onboarding_status.py`, which joins it
with what the server and the landlord say.

It's one line, a JSON object with exactly these keys:

- `client` and `member`: whose it is.
- `parts`: each of `Part`'s values, with how it `stands`, one of `Stands`' values, and `why`.
- `databases`: the landlord's names of the member's databases that SDS backs up.
- `taking`: null, or what the client approved taking over: the `app`'s uuid at the hosting, its
  `databases`' uuids by the landlord's names, and the fingerprint of that `proposal`. The landlord
  names its move and its proofs by these.

It holds no secret, and no secret's ID (rule 23). `shown_from` reads it back whole or not at all
(rule 30).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any, Final, NoReturn

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text


class Stands(Enum):
    """Where a step stands. Nothing needed is done, for a member the step has nothing to do for."""

    DONE = "done"
    NOTHING_NEEDED = "nothing needed"
    NOT_DONE = "not done"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("where a step stands is one of four; compare it with `is`")


class Part(Enum):
    """What the instance can say, one for each step it knows something of."""

    INSTANCE = "instance"
    REPORT = "readiness report"
    ADDITIONS = "what the app must add"
    APPROVAL = "client's approval"
    ONBOARDED = "onboarded"
    BACKUP = "first backup"
    UPDATE = "first update"


@dataclass(frozen=True)
class Stand:
    """Where one part stands, and why. Only done needs no reason."""

    stands: Stands
    why: str = ""

    def __post_init__(self) -> None:
        if type(self.stands) is not Stands or type(self.why) is not str:
            raise ValueError("where a part stands is a `Stands`, with why in text")
        if self.stands is not Stands.DONE and not self.why.strip():
            raise ValueError("only a part that's done needs no reason")


@dataclass(frozen=True)
class Taking:
    """The takeover the client approved, by the hosting's uuids and the proposal's fingerprint."""

    app: str
    databases: Mapping[str, str]
    proposal: str


@dataclass(frozen=True)
class Shown:
    client: str
    member: str
    parts: Mapping[Part, Stand]
    databases: tuple[str, ...] = ()
    taking: Taking | None = None


KEYS: Final = frozenset({"client", "member", "parts", "databases", "taking"})
PART_KEYS: Final = frozenset({"stands", "why"})
TAKING_KEYS: Final = frozenset({"app", "databases", "proposal"})


def text_of(shown: Shown) -> str:
    taking = shown.taking
    return compact_text(
        {
            "client": shown.client,
            "member": shown.member,
            "parts": {
                part.value: {"stands": each.stands.value, "why": each.why}
                for part, each in shown.parts.items()
            },
            "databases": list(shown.databases),
            "taking": None
            if taking is None
            else {
                "app": taking.app,
                "databases": dict(taking.databases),
                "proposal": taking.proposal,
            },
        }
    )


def shown_from(text: str, client: str, member: str) -> Shown | None:
    """What `text_of` wrote of `client`'s `member`, or None for any other text."""
    given: Any = object_from(text)
    if given is None or set(given) != KEYS:
        return None
    if (given["client"], given["member"]) != (client, member):
        return None
    try:
        parts = _parts_from(given["parts"])
        databases = _texts(given["databases"])
        taking = None if given["taking"] is None else _taking_from(given["taking"])
    except ValueError:
        # Not swallowed: None says it isn't of the contract, which the caller gives as couldn't
        # check.
        return None
    return Shown(client, member, parts, databases, taking)


def _with_keys(given: Any, keys: frozenset[str]) -> dict[str, Any]:
    if not isinstance(given, dict) or set(given) != keys:
        raise ValueError("an object doesn't have its keys")
    return given


def _texts(given: Any) -> tuple[str, ...]:
    if not isinstance(given, list) or not all(type(each) is str for each in given):
        raise ValueError("a list isn't of text")
    return tuple(given)


def _parts_from(given: Any) -> dict[Part, Stand]:
    named = _with_keys(given, frozenset(part.value for part in Part))
    found = {}
    for part in Part:
        each = _with_keys(named[part.value], PART_KEYS)
        found[part] = Stand(Stands(each["stands"]), each["why"])
    return found


def _taking_from(given: Any) -> Taking:
    taking = _with_keys(given, TAKING_KEYS)
    databases = taking["databases"]
    if not isinstance(databases, dict):
        raise ValueError("a takeover's databases aren't by their names")
    _texts([taking["app"], taking["proposal"], *databases.values()])
    return Taking(taking["app"], databases, taking["proposal"])
