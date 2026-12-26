"""House rule 5's lane: each member's backup that's due is reported through Intake's "something
happened" door, as the kind of fact `BACKUP_DUE`, whose rule gives a backup of the member's
databases (D-171; rules 4, 21, 30, 35).

A backup is due once a day, at `at` minutes after midnight, UTC (a setting): the due time is the
latest such time at or before now. The runner asks the lane on every pass, and it runs when a new
due time has come since its last run, and otherwise once `CHECK_EVERY` has passed. Each run reads
the client's members and the record of work, then, for each member house rule 5 isn't turned off
for, asks the Warden's stop at Intake (rule 35), and does what's below. A setting (`off`) or the
Warden's switch in the member's record turns the rule off, and either one is enough: a switch that
says on never overrides the setting (rule 32). For a member the switch turns off, the run raises no
missed night, and one raised before is over; its work that can't be read is still reported. A switch
that can't be read is reported as couldn't check, and the backup goes on as if it's on, since an
extra backup harms nothing; it raises no missed night, since the rule may have been off.

Once the Warden switches the rule on again for a member, a backup is due from the time of that
switch, as from a backup time: the next run starts one, whatever became of a backup started before
it, such as one that ended with nothing needed because the rule was off.

- Reads the member's footprint's databases, and which of them are ready: a database that exists, and
  that onboarding didn't create, isn't (`onboarding_proposal.databases_not_ready`). Only those that
  are ready count below. One that isn't never holds back the others' backup, and raises nothing: the
  client's onboarding page names it as not backed up.
- Raises a missed night (`BackupMissed`), which the runner sends as an alert (rule 21), for a member
  with a database ready: its last good backup, or, with none yet, its first backup, is older than a
  day and `grace` (a setting), and so is the Warden's switch that last turned the rule on again, if
  there's one. With no backup yet, that switch alone counts. A backup is as old as its work: it
  started when the backup was due, and no dump Release gets for it, even one a later retry gives
  again, is older, so `grace` covers the time a night's backup takes.
- Starts nothing while one of the member's backups is open, at any stage, so a member has one open
  backup at a time, nor when one was started at or after the due time, so a run again, or after the
  instance restarts, starts no second one.
- Otherwise, for a member with no database ready, it reports a fact with no kind, in the member's
  record, that nothing was backed up and why, once for each due time, and starts no work; for one
  with some, it reports the fact `BACKUP_DUE`, naming those, which starts the backup's work.

A work that can't be read may be an open backup, so its own member's backup doesn't start, and the
report names the work; the other members' go on. One that can't be said to be any member's holds
back none, and it's reported for the client's members as a whole.

A run that can't read the members, the record of work, a member's footprint, or a work reports
couldn't check, which the runner raises as an alert; a later run, once `CHECK_EVERY` has passed,
tries again. What arrives from the footprint and the members' list is checked by the door (rule 30);
a reader that raises is couldn't check, naming the error's type and never its text.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, time, timedelta
from typing import Final, Protocol

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.intake.answers import IntakeAnswer, couldnt_check
from sds.intake.kinds_of_fact import BACKUP_DUE, DATABASES, KINDS_OF_FACT, databases_value
from sds.intake.members import CantReadMembers, members_in
from sds.intake.something_happened import ReportedFact, something_happened
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.footprint import Databases, ReadsDatabases
from sds.members_and_directives.kinds_of_change import KINDS_OF_CHANGE
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry, Outcome, StageLine
from sds.orchestrator.place import backup_of, where_it_stands
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.record.changes_in_force import Standing, switch_of
from sds.record.member_entries import MemberName, Reported
from sds.record.member_parts import HouseRuleSwitched
from sds.record.member_record import MemberRecord
from sds.record.work_list import Gist, UnreadWork, WorkList, unread_reason

# The secret store module holds the landlord's backup caller, so it reports a backup that's due.
REPORTER: Final = Actor(ActorKind.MODULE, SECRET_STORE)
# The house rule the lane acts under.
THE_RULE: Final = 5
# How often a run checks again for a missed night, and for a backup that couldn't start.
CHECK_EVERY: Final = timedelta(hours=1)
A_DAY: Final = timedelta(days=1)
NO_DATABASE: Final = "nothing was backed up: the member's footprint names no database"
NONE_READY: Final = (
    "nothing was backed up: none of the databases the member's footprint names is ready"
)


class RecordOfWork(Record, WorkList, Protocol):
    """The record of work, which lists every work it holds."""


@dataclass(frozen=True)
class BackupReport:
    """Intake's answer for a fact one run reported for a member, or couldn't check for a member, or
    for the client's members when `member` is None."""

    member: MemberName | None
    answer: IntakeAnswer


@dataclass(frozen=True)
class BackupMissed:
    """The member had no good backup since `since`, more than a day and the grace ago: its last good
    backup, or its first backup's start, or, when it's later, the switch that turned house rule 5
    on again."""

    member: MemberName
    since: datetime


@dataclass(frozen=True)
class _Standing:
    """What the record holds of one member's backups: whether one is open, when the latest started,
    when the first started, when the latest that Release finished started, and the member's works
    that can't be read."""

    open: bool = False
    latest: datetime | None = None
    first: datetime | None = None
    last_good: datetime | None = None
    unread: tuple[UnreadWork, ...] = ()


def is_missed(last_good: datetime, now: datetime, grace: timedelta) -> bool:
    """Whether a night's been missed since the last good backup, started or due at `last_good`."""
    return now - last_good > A_DAY + grace


def due_at(now: datetime, at: int) -> datetime:
    """The latest backup time at or before `now`: `at` minutes after a midnight, UTC."""
    today = datetime.combine(now.astimezone(UTC).date(), time(), tzinfo=UTC)
    due = today + timedelta(minutes=at)
    return due if due <= now else due - A_DAY


@dataclass(kw_only=True)
class BackupLane:
    """`members` gives the client's members, a `Portfolio` or `Unread`, as the door reads them.
    `off` names the members a setting turns house rule 5 off for; `at` is the backup's time, in
    minutes after midnight, UTC; `grace` is the time past a day before a missed night is raised.
    `looked` holds what the last run looked at: None for the members' list and the record, each
    member the Warden's switch turns the rule off for, and each member whose footprint's databases
    it read, but for one in `_missed` with no database ready, since a night with nothing backed up
    makes no other good. A work that can't be read is told by its
    report, not here: that report says that its member, or every member when it may be anyone's,
    wasn't looked at whole. `_missed` holds the members whose missed night was raised, each until a
    run that could read every work that may be its backup finds no night missed."""

    members: Callable[[], object]
    databases: ReadsDatabases
    record: MemberRecord
    works: RecordOfWork
    stop: WardensStop
    off: frozenset[str]
    at: int
    grace: timedelta
    _last: datetime | None = field(default=None, init=False)
    _due: datetime | None = field(default=None, init=False)
    looked: set[MemberName | None] = field(default_factory=set, init=False)
    _missed: set[MemberName] = field(default_factory=set, init=False)

    def report(self, now: datetime) -> tuple[BackupReport | BackupMissed, ...]:
        """One report for each fact reported, each missed night, and each couldn't check."""
        self.looked = set()
        due = due_at(now, self.at)
        if self._last is not None and due == self._due and now < self._last + CHECK_EVERY:
            return ()
        self._last, self._due = now, due
        try:
            listed = self.members()
            members = sorted(members_in(listed), key=lambda name: name.name)
            standing = self._standing()
        except CantReadMembers as error:
            # Not swallowed: couldn't check, with the reason, which the runner raises.
            return (BackupReport(None, couldnt_check(str(error))),)
        except Exception as error:
            # Not swallowed: couldn't check, naming the error's type. Its text can hold a row's.
            return (
                BackupReport(None, couldnt_check(f"the record of work: {type(error).__name__}")),
            )
        self.looked.add(None)
        reports: list[BackupReport | BackupMissed] = []
        anyones = standing.get(None, _Standing()).unread
        for member in members:
            if read_stop(self.stop, Stage.INTAKE).switch is not Switch.CLEAR:
                break
            if member.name not in self.off:
                its = standing.get(member, _Standing())
                reports += self._member(member, listed, its, anyones, due, now)
        if anyones:
            why = couldnt_check(unread_reason(anyones))
            reports.append(BackupReport(None, why))
        return tuple(reports)

    def _member(
        self,
        member: MemberName,
        listed: object,
        standing: _Standing,
        anyones: tuple[UnreadWork, ...],
        due: datetime,
        now: datetime,
    ) -> list[BackupReport | BackupMissed]:
        """What the run reports for the member. `anyones` are the works that can't be read and may
        be any member's, so its backups too."""
        switch = switch_of(self.record, member, THE_RULE)
        if isinstance(switch, Standing) and not switch.in_force:
            self._missed.discard(member)
            self.looked.add(member)
            return self._unread(member, standing)
        due = max(due, _on_since(switch) or due)
        try:
            _, databases = self.databases.databases(member)
            told = not databases.ready and self._told(member, due)
        except Exception as error:
            # Not swallowed: couldn't check for the member, naming the error's type.
            why = f"its footprint's databases: {type(error).__name__} couldn't be checked"
            return [BackupReport(member, couldnt_check(why))]
        if isinstance(switch, Unread):
            # When the rule was last switched on isn't known, so neither is whether one was missed.
            reports: list[BackupReport | BackupMissed] = [
                BackupReport(member, couldnt_check(switch.reason))
            ]
        else:
            known = (standing.last_good or standing.first, _on_since(switch))
            since = max((each for each in known if each is not None), default=None)
            unread = bool(standing.unread or anyones)
            reports = self._missed_night(member, since, databases, now, unread=unread)
        if databases.ready or member not in self._missed:
            self.looked.add(member)
        if standing.unread:
            return [*reports, *self._unread(member, standing)]
        if told or standing.open or (standing.latest is not None and standing.latest >= due):
            return reports
        answer = self._send(member, listed, databases, due, now)
        return [*reports, BackupReport(member, answer)]

    def _missed_night(
        self,
        member: MemberName,
        since: datetime | None,
        databases: Databases,
        now: datetime,
        *,
        unread: bool,
    ) -> list[BackupReport | BackupMissed]:
        """The member's missed night, counted from `since`, or none. `unread` says that a work that
        may be its backup can't be read, so a night raised before isn't known to be over."""
        if since is None or not is_missed(since, now, self.grace):
            if not unread:
                self._missed.discard(member)
            return []
        if not databases.ready:
            return []
        self._missed.add(member)
        return [BackupMissed(member, since)]

    def _unread(self, member: MemberName, standing: _Standing) -> list[BackupReport | BackupMissed]:
        """Couldn't check, naming the member's works that can't be read; nothing for none."""
        if not standing.unread:
            return []
        return [BackupReport(member, couldnt_check(unread_reason(standing.unread)))]

    def _send(
        self,
        member: MemberName,
        listed: object,
        databases: Databases,
        due: datetime,
        now: datetime,
    ) -> IntakeAnswer:
        """The backup that's due through the door, or the line saying no database is ready."""
        if databases.ready:
            fact = ReportedFact(
                member=member,
                fact=_due_fact(due),
                happened=f"the member's backup due at {due.isoformat()}",
                by=REPORTER,
                at=now,
                kind=BACKUP_DUE.name,
                values=((DATABASES, databases_value(databases.ready)),),
            )
        else:
            why = NONE_READY if databases.names else NO_DATABASE
            fact = ReportedFact(
                member=member, fact=_nothing_fact(due), happened=why, by=REPORTER, at=now
            )
        try:
            return something_happened(
                self.record, self.works, listed, KINDS_OF_FACT, KINDS_OF_CHANGE, fact
            )
        except Exception as error:
            # Not swallowed: couldn't check for the member, naming the error's type.
            return couldnt_check(f"the door raised {type(error).__name__}")

    def _told(self, member: MemberName, due: datetime) -> bool:
        """Whether the member's record holds the line that nothing was backed up at `due`."""
        name = _nothing_fact(due)
        return any(
            type(entry) is Reported and entry.name == name for entry in self.record.entries(member)
        )

    def _standing(self) -> dict[MemberName | None, _Standing]:
        """Each member's backups, as the record holds them, and, under None, the works that can't be
        read and may be anyone's. Raises when the record can't be read."""
        found: dict[MemberName | None, _Standing] = {}
        for its in self.works.gists(BACKUP).values():
            if isinstance(its, UnreadWork):
                # A rotation is no member's, and its own lane reports it.
                if its.member is not None or its.is_anyones:
                    was = found.get(its.member, _Standing())
                    found[its.member] = replace(was, unread=(*was.unread, its))
            elif its is not None:
                found[its.member] = _with(found.get(its.member, _Standing()), its)
        return found


def _on_since(switch: Standing[HouseRuleSwitched] | None | Unread) -> datetime | None:
    """When the Warden switched the rule on again, for a rule that's on by its switch."""
    return switch.newest.at if isinstance(switch, Standing) and switch.in_force else None


def _due_fact(due: datetime) -> str:
    return f"backup due at {due.isoformat()}"


def _nothing_fact(due: datetime) -> str:
    return f"no backup at {due.isoformat()}"


@dataclass(frozen=True)
class _Backup:
    """One backup's work: whose it is, when it started, whether it's open, and whether Release
    finished it."""

    member: MemberName
    started: datetime
    is_open: bool
    is_good: bool


def _backup(work: str, entries: Sequence[Entry]) -> _Backup | None:
    backup = backup_of(work, entries)
    if backup is None:
        return None
    place = where_it_stands(work, entries)
    return _Backup(
        member=MemberName(client=backup.client, name=backup.member),
        started=backup.at,
        is_open=place is None or not (place.finished or place.ended is not None),
        is_good=any(
            isinstance(entry, StageLine)
            and (entry.stage, entry.outcome) == (Stage.RELEASE, Outcome.DONE)
            for entry in entries
        ),
    )


BACKUP: Final = Gist("a member's backup", _backup)


def _with(was: _Standing, backup: _Backup) -> _Standing:
    good = backup.started if backup.is_good else None
    return replace(
        was,
        open=was.open or backup.is_open,
        latest=max(filter(None, (was.latest, backup.started))),
        first=min(filter(None, (was.first, backup.started))),
        last_good=max(filter(None, (was.last_good, good)), default=None),
    )
