"""The Warden's report that a secret is exposed (rules 4, 11, 21, 23, 24, and 30): it picks the door
the secret's response starts at, so the Warden names the secret and nothing else.

A secret SDS rotates (`ROTATED`), or the copy a rotation keeps of one (`KEPT`), goes to the door for
a secret to rotate (`rotation`), and is rotated at once. One SDS can't rotate goes to the door for
an exposed credential (`exposure`), and the client and the Warden are told until it's marked
rotated. A name the secret inventory doesn't hold is refused in words that don't repeat it: a value
may have been given in a name's place. Reported again while its response is open, the secret finds
that work or notice. While a rotation that may have switched already is open, or one for another
reason, the report is recorded as a rotation of its own, which rotates the secret once that one has
ended.

The entry is by the command, as a module (`COMMAND`), and its fact names the Warden who reported it
and when: the last release reads no entry of these kinds that's by the Warden.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Final

from sds.identity_and_secrets.inventory import INVENTORY, KEPT, ROTATED
from sds.intake.answers import IntakeAnswer, Refusal, Taken, refused
from sds.intake.exposure import ExposureFact, ExposureWorks, an_exposure
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import WhyRotate

COMMAND: Final = "sds-report-exposure"
REPORTED: Final = "{secret} reported exposed by the Warden, {by}, at {at}"
NOT_IN_THE_INVENTORY: Final = "the secret inventory holds no secret by the name given"
NOT_FOR_A_MEMBER: Final = "the secret isn't one that a member has"
NO_NAME: Final = "the Warden who reports it isn't named"


class Response(Enum):
    ROTATION = "SDS rotates it"
    NOTICE = (
        "SDS can't rotate it, so the Warden and the client are told until it's marked rotated in"
        " Change Manager"
    )


@dataclass(frozen=True)
class Reported:
    """What Intake answered, and, when it stored the report, which response is open."""

    answer: IntakeAnswer
    response: Response | None = None


@dataclass(frozen=True, kw_only=True)
class ExposureReported:
    """The Warden's report: the client, the secret's name in the inventory, the client's member it's
    for, or None, the Warden's name, and when."""

    client: str
    secret: str
    member: str | None
    by: str
    at: datetime


def report_an_exposure(
    works: ExposureWorks,
    client: object,
    members: Callable[[], object],
    report: ExposureReported,
) -> Reported:
    """Starts the response, or finds it open. `client` is the `Client` whose instance this is, and
    `members` gives its members, a `Portfolio` or `Unread`: asked only for a secret SDS can't
    rotate, so members that can't be read hold back no rotation."""
    if report.secret not in {each.name for each in INVENTORY}:
        return Reported(refused(Refusal.NOT_WHOLE, NOT_IN_THE_INVENTORY))
    if not report.by.strip():
        return Reported(refused(Refusal.NOT_WHOLE, NO_NAME))
    secret = KEPT.get(report.secret, report.secret)
    fact = REPORTED.format(secret=report.secret, by=report.by, at=report.at.isoformat())
    by = Actor(ActorKind.MODULE, COMMAND)
    if secret in ROTATED:
        if report.member is not None:
            return Reported(refused(Refusal.NOT_WHOLE, NOT_FOR_A_MEMBER))
        rotation = RotationFact(
            client=report.client,
            secret=secret,
            why=WhyRotate.EXPOSED,
            fact=fact,
            by=by,
            at=report.at,
        )
        return _reported(a_secret_to_rotate(works, client, rotation), Response.ROTATION)
    exposure = ExposureFact(
        client=report.client, secret=secret, fact=fact, by=by, at=report.at, member=report.member
    )
    return _reported(an_exposure(works, members(), exposure), Response.NOTICE)


def _reported(answer: IntakeAnswer, response: Response) -> Reported:
    return Reported(answer, response if answer.taken is Taken.STORED else None)
