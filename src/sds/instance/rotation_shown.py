"""What `sds-rotate-secret` says of one secret's rotation: the contract between it, which prints it
as its last line, and `deploy/server/rotate_every_client.py`, which reads it from outside the
instance (rule 30). It holds names and fixed words, and no secret, nor a secret's ID (rule 23)."""

from dataclasses import dataclass
from typing import Any, Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.identity_and_secrets.rotation_record import Stands


@dataclass(frozen=True)
class RotationShown:
    """`work` is the rotation's name in the record, or empty when none was asked for, which only the
    Warden's stop makes so. `why` says why it stands so, and only a rotated one needs none.
    `rotates` names every secret this instance rotates, so a reader knows of each."""

    client: str
    secret: str
    work: str
    stands: Stands
    why: str
    rotates: tuple[str, ...]

    def __post_init__(self) -> None:
        texts = (self.client, self.secret, self.work, self.why, *self.rotates)
        if not all(type(each) is str for each in texts):
            raise ValueError("what's shown of a rotation is text")
        if not (self.client.strip() and self.secret in self.rotates):
            raise ValueError("a rotation shown names its client, and a secret the instance rotates")
        if not self.work.strip() and self.stands is not Stands.STOPPED:
            raise ValueError("only a rotation the Warden's stop kept from starting has no work")
        if not self.why.strip() and self.stands is not Stands.ROTATED:
            raise ValueError("a rotation that isn't done says why")


KEYS: Final = frozenset({"client", "secret", "work", "stands", "why", "rotates"})


def text_of(shown: RotationShown) -> str:
    return compact_text(
        {
            "client": shown.client,
            "secret": shown.secret,
            "work": shown.work,
            "stands": shown.stands.value,
            "why": shown.why,
            "rotates": list(shown.rotates),
        }
    )


def shown_from(text: str) -> RotationShown | None:
    """What `text_of` wrote, or None for any other text."""
    given: Any = object_from(text)
    if given is None or set(given) != KEYS or type(given["rotates"]) is not list:
        return None
    try:
        stands, rotates = Stands(given["stands"]), tuple(given["rotates"])
        return RotationShown(**{**given, "stands": stands, "rotates": rotates})
    except ValueError:
        # Not swallowed: None says it isn't of the contract, which the caller gives as couldn't
        # check.
        return None
