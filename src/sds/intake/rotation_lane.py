"""House rule 2's lane: each secret SDS makes for itself that's past its rotation age is reported,
by the secret store module, through Intake's door for a secret to rotate (`rotation`).

For each secret SDS rotates (`ROTATED`), it works out when the secret last changed from the record:
the last rotation whose switch was done (`rotation_record.switched_at`). A rotation since then that
didn't switch it leaves it due at once, whatever its age. With no rotation in the record, it reads
when the secret last changed from the store (`secret_ages`), which counts its making. The store's
date is never read once the record holds a rotation, since Verify writes the secret's own value back
into it, which the store counts as a change. It reports the secret when it last changed at least the
rotation age ago, or is due, once the Warden's stop at Intake is clear (rule 35): until then the
report says so, and starts nothing. A report says whether the secret is past its age, whatever
became of its rotation, and the runner raises that to the Warden. The fact's name holds the secret
and when it changed, or when the rotation that didn't switch it began, so the lane run again finds
the work it started and starts no other (rule 21), and each rotation makes the next fact. A read
that couldn't check, or a secret the store doesn't hold, is couldn't check for that secret, and
starts nothing; the runner raises it as an alert (rule 21).

A rotation that can't be read holds back its own secret, whose report names it, and no other. A work
that can't be read and may be anyone's holds back none, and has a report of its own that names no
secret. A member's work is no rotation, so one that can't be read holds back none here. The door is
given the record without the works that can't be read.

The rotation age and how often the lane runs are settings (house rule 2, `rotation_settings`); the
code declares their defaults here, and the wiring reads the values. A report asked for before
`every` has passed since the last run gives nothing.
"""

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final, Protocol

from sds.identity_and_secrets.inventory import ROTATED
from sds.identity_and_secrets.rotation_record import switched_at
from sds.identity_and_secrets.rotation_values import check_rotated
from sds.identity_and_secrets.secret_ages import ROTATION_AGE, Changed, ReadsAges, changed_at
from sds.intake.answers import IntakeAnswer, couldnt_check
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.members_and_directives.people import Client
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry, SecretToRotate, WhyRotate
from sds.orchestrator.place import rotation_of
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.record.work_list import UnreadWork, WorkList, read_work, unread_reason

# How often the lane runs, when no setting says.
LANE_EVERY: Final = timedelta(hours=1)
PAST_ITS_AGE: Final = "{secret} past its rotation age, last changed {at}"
NOT_SWITCHED: Final = "{secret} due again: the rotation that began {began} didn't switch it"


def check_rotation_age(age: object) -> timedelta:
    """A rotation age, or how often the lane runs, is a positive time. Raises `ValueError`."""
    if type(age) is not timedelta or age <= timedelta(0):
        raise ValueError("a rotation age, and how often the lane runs, is a positive time")
    return age


class RecordOfWork(Record, WorkList, Protocol):
    """The record of work, which lists every work it holds."""


@dataclass(frozen=True)
class RotationReport:
    """What one secret's report came to: Intake's answer, or None when it isn't past its age. With
    no `secret`, it's couldn't check, for works that can't be read and may be anyone's. `past` is
    whether the secret is known to be past its age."""

    secret: str | None
    answer: IntakeAnswer | None
    past: bool = False


@dataclass(frozen=True)
class _Read:
    """The works a run could read, each with its entries, and those it couldn't. It meets the door's
    `RotationWorks`: it lists only the works that can be read, and reads and adds each afresh."""

    record: RecordOfWork
    whole: dict[str, tuple[Entry, ...]]
    unread: tuple[UnreadWork, ...]

    def works(self) -> Sequence[str]:
        return tuple(self.whole)

    def entries(self, work: str) -> Sequence[Entry]:
        return self.record.entries(work)

    def add(self, entry: Entry) -> None:
        self.record.add(entry)


@dataclass(kw_only=True)
class RotationLane:
    """`by` is the secret store module, which reports each fact. `turn` is held from the read of the
    works until each rotation is started, so no other process starts one between."""

    client: Client
    works: RecordOfWork
    ages: ReadsAges
    stop: WardensStop
    by: Actor
    rotation_age: timedelta = ROTATION_AGE
    every: timedelta = LANE_EVERY
    turn: Callable[[], AbstractContextManager[None]] = nullcontext
    _last: datetime | None = field(default=None, init=False)
    _held: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        check_rotation_age(self.rotation_age)
        check_rotation_age(self.every)
        if type(self.by) is not Actor or self.by.kind is not ActorKind.MODULE:
            raise ValueError("a secret to rotate is reported by a module")

    def report(self, now: datetime) -> tuple[RotationReport, ...]:
        """A run the stop held a rotation back in is made again as soon as the stop is clear."""
        if self._last is not None and now < self._last + self.every:
            if not self._held or read_stop(self.stop, Stage.INTAKE).switch is not Switch.CLEAR:
                return ()
        self._last, self._held = now, False
        with self.turn():
            read = self._read()
            reports = [self._report(secret, read, now) for secret in ROTATED]
        of_anyone = [each for each in read.unread if each.is_anyones]
        if of_anyone:
            reports.append(RotationReport(None, couldnt_check(unread_reason(of_anyone))))
        return tuple(reports)

    def _read(self) -> _Read:
        """Every work, read once for the run. Raises when the record can't be read."""
        whole: dict[str, tuple[Entry, ...]] = {}
        unread: list[UnreadWork] = []
        for work in tuple(self.works.works()):
            entries = read_work(self.works, work)
            if isinstance(entries, UnreadWork):
                unread.append(entries)
            else:
                whole[work] = entries
        return _Read(self.works, whole, tuple(unread))

    def _report(self, secret: str, read: _Read, now: datetime) -> RotationReport:
        check_rotated(secret)
        unread = [each for each in read.unread if self._rotates(secret, each.opening)]
        if unread:
            return RotationReport(secret, couldnt_check(unread_reason(unread)))
        switched, unswitched, for_its_age = self._rotations(secret, read)
        past = switched is not None and now - switched >= self.rotation_age
        if unswitched is not None:
            said = NOT_SWITCHED.format(secret=secret, began=unswitched.at.isoformat())
            past = past or for_its_age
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
            said, past = PAST_ITS_AGE.format(secret=secret, at=switched.isoformat()), True
        stop = read_stop(self.stop, Stage.INTAKE)
        if stop.switch is not Switch.CLEAR:
            self._held = True
            return RotationReport(secret, couldnt_check(stop.reason), past)
        fact = RotationFact(
            client=self.client.name,
            secret=secret,
            why=WhyRotate.PAST_ITS_AGE,
            fact=said,
            by=self.by,
            at=now,
        )
        return RotationReport(secret, a_secret_to_rotate(read, fact), past)

    def _rotates(self, secret: str, opening: Entry | None) -> bool:
        """Whether the work the entry opened rotates the client's secret."""
        return isinstance(opening, SecretToRotate) and (opening.client, opening.secret) == (
            self.client.name,
            secret,
        )

    def _rotations(
        self, secret: str, read: _Read
    ) -> tuple[datetime | None, SecretToRotate | None, bool]:
        """When the record's last rotation of the secret switched it, and the first entry of the
        latest rotation of it since then that hasn't switched it; None for either when there's
        none. And whether any such rotation was for its age: one can wait beside an exposure's."""
        switched: datetime | None = None
        began: list[SecretToRotate] = []
        for work, entries in read.whole.items():
            rotation = rotation_of(work, entries)
            if rotation is None or not self._rotates(secret, rotation):
                continue
            at = switched_at(work, entries)
            if at is None:
                began.append(rotation)
            elif switched is None or at > switched:
                switched = at
        since = [each for each in began if switched is None or each.at > switched]
        for_its_age = any(each.why is WhyRotate.PAST_ITS_AGE for each in since)
        return switched, max(since, key=lambda each: each.at, default=None), for_its_age
