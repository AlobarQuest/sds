"""House rule 2's lane: each secret SDS makes for itself that's past its rotation age is reported,
by the secret store module, through Intake's door for a secret to rotate (`rotation`).

For each secret SDS rotates (`ROTATED`), it asks the Warden's stop at Intake (rule 35), then works
out when the secret last changed from the record: the last rotation whose switch was done
(`rotation_record.switched_at`). A rotation since then that didn't switch it leaves it due at once,
whatever its age. With no rotation in the record, it reads when the secret last changed from the
store (`secret_ages`), which counts its making. The store's date is never read once the record
holds a rotation, since Verify writes the secret's own value back into it, which the store counts
as a change. It reports the secret when it last changed at least the rotation age ago, or is due.
The fact's name holds the secret and when it changed, or when the rotation that didn't switch it
began, so the lane run again finds the work it started and starts no other (rule 21), and each
rotation makes the next fact. A read that couldn't check, or a secret the store doesn't hold, is
couldn't check for that secret, and starts nothing; the runner raises it as an alert (rule 21).

The rotation age and how often the lane runs are settings (house rule 2, `rotation_settings`); the
code declares their defaults here, and the wiring reads the values. A report asked for before
`every` has passed since the last run gives nothing.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final

from sds.identity_and_secrets.rotation import ROTATED, check_rotated
from sds.identity_and_secrets.rotation_record import switched_at
from sds.identity_and_secrets.secret_ages import Changed, ReadsAges, changed_at
from sds.intake.answers import IntakeAnswer, couldnt_check
from sds.intake.rotation import RotationFact, RotationWorks, a_secret_to_rotate
from sds.members_and_directives.people import Client
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import WhyRotate
from sds.orchestrator.place import rotation_of
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop

# The defaults of house rule 2's two settings.
ROTATION_AGE: Final = timedelta(days=90)
LANE_EVERY: Final = timedelta(hours=1)
PAST_ITS_AGE: Final = "{secret} past its rotation age, last changed {at}"
NOT_SWITCHED: Final = "{secret} due again: the rotation that began {began} didn't switch it"


def check_rotation_age(age: object) -> timedelta:
    """A rotation age, or how often the lane runs, is a positive time. Raises `ValueError`."""
    if type(age) is not timedelta or age <= timedelta(0):
        raise ValueError("a rotation age, and how often the lane runs, is a positive time")
    return age


@dataclass(frozen=True)
class RotationReport:
    """What one secret's report came to: Intake's answer, or None when it isn't past its age."""

    secret: str
    answer: IntakeAnswer | None


@dataclass(kw_only=True)
class RotationLane:
    """`by` is the secret store module, which reports each fact."""

    client: Client
    works: RotationWorks
    ages: ReadsAges
    stop: WardensStop
    by: Actor
    rotation_age: timedelta = ROTATION_AGE
    every: timedelta = LANE_EVERY
    _last: datetime | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        check_rotation_age(self.rotation_age)
        check_rotation_age(self.every)
        if type(self.by) is not Actor or self.by.kind is not ActorKind.MODULE:
            raise ValueError("a secret to rotate is reported by a module")

    def report(self, now: datetime) -> tuple[RotationReport, ...]:
        if self._last is not None and now < self._last + self.every:
            return ()
        self._last = now
        return tuple(self._report(secret, now) for secret in ROTATED)

    def _report(self, secret: str, now: datetime) -> RotationReport:
        check_rotated(secret)
        stop = read_stop(self.stop, Stage.INTAKE)
        if stop.switch is not Switch.CLEAR:
            return RotationReport(secret, couldnt_check(stop.reason))
        switched, unswitched = self._rotations(secret)
        if unswitched is not None:
            said = NOT_SWITCHED.format(secret=secret, began=unswitched.isoformat())
        else:
            if switched is None:
                changed = changed_at(self.ages, self.client, secret)
                if changed.answer is Changed.NOT_THERE:
                    return RotationReport(
                        secret, couldnt_check("the store doesn't hold the secret")
                    )
                if changed.answer is not Changed.AT or changed.at is None:
                    return RotationReport(secret, couldnt_check(f"its age: {changed.reason}"))
                switched = changed.at
            if now - switched < self.rotation_age:
                return RotationReport(secret, None)
            said = PAST_ITS_AGE.format(secret=secret, at=switched.isoformat())
        fact = RotationFact(
            client=self.client.name,
            secret=secret,
            why=WhyRotate.PAST_ITS_AGE,
            fact=said,
            by=self.by,
            at=now,
        )
        return RotationReport(secret, a_secret_to_rotate(self.works, fact))

    def _rotations(self, secret: str) -> tuple[datetime | None, datetime | None]:
        """When the record's last rotation of the secret switched it, and when the latest rotation
        of it since then began that hasn't switched it; None for either when there's none."""
        switched: datetime | None = None
        began: list[datetime] = []
        for work in tuple(self.works.works()):
            entries = self.works.entries(work)
            rotation = rotation_of(work, entries)
            if rotation is None or (rotation.client, rotation.secret) != (self.client.name, secret):
                continue
            at = switched_at(work, entries)
            if at is None:
                began.append(rotation.at)
            elif switched is None or at > switched:
                switched = at
        since = [at for at in began if switched is None or at > switched]
        return switched, max(since, default=None)
