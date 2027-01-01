"""The Warden's ask that a secret SDS makes for itself is rotated (house rule 2; rules 4, 11, 21,
and 30), whether or not it's exposed or old. It goes to the door for a secret to rotate
(`rotation`), by the Warden, by name.

One ask may cover many secrets, one after another, and many clients. Its name is when it was made
(`name_of`), and the record's fact is the secret and that name. So the same ask sent again finds
what it started, whoever sends it, and what rotated the secret since the ask answers it too.
"""

from datetime import UTC, datetime
from typing import Final

from sds.intake.answers import IntakeAnswer, Refusal, refused
from sds.intake.rotation import RotationFact, RotationWorks, a_secret_to_rotate
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import WhyRotate

ASKED: Final = "{secret}, as the Warden asked at {ask}"
NOT_AN_ASKS_NAME: Final = "the ask's name isn't one that an ask is given"
NO_NAME: Final = "the Warden who asks isn't named"


def name_of(asked: datetime) -> str:
    return asked.astimezone(UTC).isoformat()


def asked_at(ask: str) -> datetime | None:
    """When the ask of this name was made, or None for a name `name_of` doesn't give."""
    try:
        asked = datetime.fromisoformat(ask)
        return asked if asked.tzinfo is not None and name_of(asked) == ask else None
    except (ValueError, OverflowError):
        # Not swallowed: None says it isn't an ask's name, which each caller refuses.
        return None


def ask_for_a_rotation(
    works: RotationWorks,
    client: object,
    *,
    whose: str,
    secret: str,
    ask: str,
    by: str,
    at: datetime,
) -> IntakeAnswer:
    """Starts the rotation, or finds the one that answers the ask. `client` is the `Client` whose
    instance this is, and `whose` the name of the one asked for. No answer repeats a name given."""
    asked = asked_at(ask)
    if asked is None:
        return refused(Refusal.NOT_WHOLE, NOT_AN_ASKS_NAME)
    if not by.strip():
        return refused(Refusal.NOT_WHOLE, NO_NAME)
    fact = RotationFact(
        client=whose,
        secret=secret,
        why=WhyRotate.THE_WARDEN_ASKED,
        fact=ASKED.format(secret=secret, ask=ask),
        by=Actor(ActorKind.WARDEN, by),
        at=at,
        asked=asked,
    )
    return a_secret_to_rotate(works, client, fact)
