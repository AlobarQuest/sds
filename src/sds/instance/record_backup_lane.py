"""The lane that has the landlord back up the instance's own record each night (rules 11, 21, 28,
and 35).

A backup is due once a day, at the time house rule 5's lane has for the members'
(`sds.intake.backup_lane.due_at`). A run whose night has no entry yet asks the landlord to back up
the record, by the landlord's name for it (`record_resource`), and adds the night's entry,
`RecordBackedUp`, once the landlord says it's stored. The entry is the whole account of it: nothing
of a client's changes, so it isn't a piece of work through the flow.

- **One ask id for a night** (`night_ask_id`), so an ask made again after a crash, a lost reply, or
  an entry that wasn't added gives the first backup's reply, and nothing is dumped twice.
- **A failure** is reported, and the night is asked for again once `CHECK_EVERY` has passed since
  the ask ended, or at once by a new process.
- **A missed night** is reported after a failed ask, when the last good night in the record is older
  than a day and `grace`, or when there has never been one. It's worked out from the record alone,
  so a restart neither forgets it nor makes a new one. It's open until a backup is stored.
- **A record that can't be read** is couldn't check: whether a night was missed isn't known, so the
  run asks for nothing and closes nothing.
- **The Warden's stop** holds the lane: the runner starts no run under it, and a run that finds it
  set right before the ask asks nothing and reports nothing. The first run after it clears asks. An
  ask already sent when it's set can't be taken back, so its entry is still added.

An ask can take as long as `BACKUP_TIMEOUT`, so the lane has a time limit of its own, `TIME_LIMIT`,
and a runner asked to end doesn't wait for it (`off_the_loop.RECORD_BACKUP`).
"""

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Final, Protocol

import structlog

from sds.identity_and_secrets.landlord_backup import (
    BACKUP_TIMEOUT,
    BackedUp,
    Backup,
    BackupAnswer,
    couldnt_back_up,
)
from sds.identity_and_secrets.values import Fingerprint
from sds.intake.backup_lane import CHECK_EVERY, due_at, is_missed
from sds.orchestrator.actors import Actor
from sds.orchestrator.entries import Entry
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.record.record_backups import RecordBackedUp, last_good_night, record_backups_work

LOG = structlog.get_logger(__name__)

# The seconds one run may take: the ask's longest, and 15 minutes for the record's reads and entry.
TIME_LIMIT: Final = BACKUP_TIMEOUT + 900


def record_resource(client: str) -> str:
    """The landlord's name for the record of `client`'s instance."""
    return f"{client}-record"


def night_ask_id(client: str, night: datetime) -> str:
    """The ask id of the record's backup due at `night`: the same for each ask of that night."""
    digest = hashlib.sha256(f"{client}\n{night.isoformat()}".encode()).hexdigest()
    return f"record-backup-{digest[:32]}"


class Night(Enum):
    GOOD = "the night's backup is stored"
    REFUSED = "the landlord refused the backup"
    COULDNT_CHECK = "the backup isn't known to be stored"
    MISSED = "the last good night is too old, or there has never been one"
    UNREAD = "the record's backups can't be read"


@dataclass(frozen=True)
class RecordBackupReport:
    """`reason` says why, for a refusal and for either couldn't check. `last_good` is a missed
    night's last good one, or None when there has never been one."""

    night: Night
    reason: str = ""
    last_good: datetime | None = None


class RecordsEntries(Protocol):
    def entries(self, work: str) -> Sequence[Entry]: ...

    def add(self, entry: Entry) -> None: ...


@dataclass(kw_only=True)
class RecordBackupLane:
    """`client` is the client's name, and `by` the instance. `back_up` is the landlord's backup
    caller's. `at` and `grace` are the members' backups' own. `clock` gives the time an ask ended,
    which can be over an hour after its run began."""

    client: str
    by: Actor
    record: RecordsEntries
    back_up: Callable[[str, str], BackupAnswer]
    stop: WardensStop
    at: int
    grace: timedelta
    clock: Callable[[], datetime]
    _last: datetime | None = field(default=None, init=False)
    _due: datetime | None = field(default=None, init=False)

    def report(self, now: datetime) -> tuple[RecordBackupReport, ...]:
        """What the run came to, or nothing when it wasn't time for one or the stop held it."""
        due = due_at(now, self.at)
        if self._last is not None and due == self._due and now < self._last + CHECK_EVERY:
            return ()
        if read_stop(self.stop, Stage.INTAKE).switch is not Switch.CLEAR:
            return ()
        self._last, self._due = now, due
        try:
            last_good = last_good_night(self.record.entries(record_backups_work(self.client)))
        except Exception as error:
            # Not swallowed: couldn't check, naming the error's type. Its text can hold a row's.
            why = f"the record's backups can't be read: {type(error).__name__}"
            return (RecordBackupReport(Night.UNREAD, why),)
        if last_good is not None and last_good >= due:
            return (RecordBackupReport(Night.GOOD),)
        asked = self._ask(due, now)
        if asked.night is Night.GOOD:
            return (asked,)
        self._last = ended = self.clock()
        if last_good is None or is_missed(last_good, ended, self.grace):
            return (asked, RecordBackupReport(Night.MISSED, last_good=last_good))
        return (asked,)

    def _ask(self, night: datetime, now: datetime) -> RecordBackupReport:
        try:
            answer = self.back_up(record_resource(self.client), night_ask_id(self.client, night))
        except Exception as error:
            # Not swallowed: couldn't check, naming the error's type, and asked again later.
            answer = couldnt_back_up(f"the ask raised {type(error).__name__}")
        if answer.backup is not None:
            return self._enter(night, answer.backup, now)
        if answer.answer is Backup.REFUSED and answer.refusal is not None:
            return RecordBackupReport(Night.REFUSED, answer.refusal.value)
        return RecordBackupReport(Night.COULDNT_CHECK, answer.reason)

    def _enter(self, night: datetime, backup: BackedUp, now: datetime) -> RecordBackupReport:
        try:
            self.record.add(
                RecordBackedUp(
                    work=record_backups_work(self.client),
                    stage=Stage.INTAKE,
                    round=1,
                    by=self.by,
                    at=now,
                    night=night,
                    time=backup.time,
                    size=backup.size,
                    sha256=Fingerprint(backup.sha256),
                )
            )
        except Exception as error:
            # Not swallowed: couldn't check, naming the error's type. The next run asks again, and
            # the landlord gives the same backup.
            why = f"it's stored, and its entry isn't known to be added: {type(error).__name__}"
            return RecordBackupReport(Night.COULDNT_CHECK, why)
        LOG.info("the record was backed up", night=night.isoformat(), size=backup.size)
        return RecordBackupReport(Night.GOOD)
