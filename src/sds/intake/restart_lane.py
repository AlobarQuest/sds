"""House rule 4's lane: each member's app that's down by accident is reported, by the health
module, through Intake's "something happened" door, as the kind of fact `APP_DOWN`, whose rule
gives a restart (D-154; rules 4, 21, 30, 35).

The runner asks it on every pass, and it runs once `every` has passed since its last run. Each run
reads the client's members, then, for each one, asks the Warden's stop at Intake (rule 35), reads
the member's footprint Release part, and for an app that deploys reads the health address it keeps,
up to `TRIES` times. One read that passes is up. A reply that isn't 200 on each try is down. Any
other mix is couldn't check, which is never down: it starts no work, and once an app has been
couldn't check for longer than `couldnt_check_after`, Intake's time limit, each run reports it as
couldn't check, which the runner raises as an alert (rule 21).

An app that's down isn't reported when it's down by design (HQ's call, 2026-12-17): house rule 4 is
turned off for its member (`off`, a setting), or its member has work, of any kind, standing at
Release or at Watch and report, since a deploy or a rollback is SDS's own plan (D-154 covers a
failed release). That's read from the record after the app's health, since the runner steps works
while the lane runs, so a deploy that began before or during the reads is seen. Zero `attempts`
starts no restart, and reads nothing. Nor is it reported while a restart of it is open, at any
stage, so one app has one open restart at a time. When `attempts` restarts of it were asked within
`window` before the run, each counted from Release's first reply to its restart ask, so a restart
closed before Release counts for none and each of the Warden's retries, which asks anew, counts for
one, the lane starts no new one and reports that it's past the limit, which the runner raises as an
alert.

The fact's name holds the app and the time of the run, so a later run that finds the app down again
after its restart ended starts a new work. What arrives from the footprint and the members' list is
checked by the door (rule 30); a reader that raises is couldn't check, naming the error's type and
never its text. The members it's turned off for, how often it runs, and the restarts it may start
in a window are house rule 4's settings (`restart_settings`).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final, Protocol

from sds.checks.result import Answer
from sds.intake.answers import IntakeAnswer, couldnt_check
from sds.intake.kinds_of_fact import APP_DOWN, KINDS_OF_FACT
from sds.intake.members import CantReadMembers, members_in
from sds.intake.something_happened import ReportedFact, something_happened
from sds.members_and_directives.footprint import Deploys, ReadsReleaseParts
from sds.members_and_directives.kinds_of_change import KINDS_OF_CHANGE
from sds.modules.health.answers import HealthAnswer
from sds.modules.health.call import MODULE as HEALTH
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry, Replied
from sds.orchestrator.place import first_entry, restart_of, where_it_stands
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.orchestrator.this_round import TRIES
from sds.record.member_entries import MemberName
from sds.record.member_record import MemberRecord
from sds.record.work_list import WorkList
from sds.release.restart import RESTART

REPORTER: Final = Actor(ActorKind.MODULE, HEALTH)
# The stages where a member's own work stands that makes its app down by design.
BY_DESIGN_AT: Final = frozenset({Stage.RELEASE, Stage.WATCH_AND_REPORT})

type ReadsHealth = Callable[[str, str], HealthAnswer]


class RecordOfWork(Record, WorkList, Protocol):
    """The record of work, which lists every work it holds."""


@dataclass(frozen=True)
class RestartReport:
    """What one run came to for a member, or for the client's members when `member` is None:
    Intake's answer for a fact reported, or couldn't check; or, with no answer, that the app's
    restarts are past their limit."""

    member: MemberName | None
    answer: IntakeAnswer | None

    @property
    def past_the_limit(self) -> bool:
        return self.answer is None


@dataclass(frozen=True)
class _Standing:
    """What the record holds of one member's work: whether any stands at Release or Watch and
    report, whether a restart is open, and when Release asked each of its restarts."""

    by_design: bool = False
    restart_open: bool = False
    restarts: tuple[datetime, ...] = ()


@dataclass(kw_only=True)
class RestartLane:
    """`members` gives the client's members, a `Portfolio` or `Unread`, as the door reads them.
    `health` reads one host and path once. `off` names the members house rule 4 is turned off
    for. `looked` holds what the last run looked at whole: each member whose app it could check, and
    None for the members' list."""

    members: Callable[[], object]
    parts: ReadsReleaseParts
    health: ReadsHealth
    record: MemberRecord
    works: RecordOfWork
    stop: WardensStop
    off: frozenset[str]
    every: timedelta
    attempts: int
    window: timedelta
    couldnt_check_after: timedelta
    _last: datetime | None = field(default=None, init=False)
    _unsure_since: dict[MemberName | None, datetime] = field(default_factory=dict, init=False)
    looked: set[MemberName | None] = field(default_factory=set, init=False)

    def report(self, now: datetime) -> tuple[RestartReport, ...]:
        """One report for each app reported down, past its limit, or couldn't check past Intake's
        time limit; none for an app that's up, down by design, or already being restarted."""
        self.looked = set()
        if not self.attempts or (self._last is not None and now < self._last + self.every):
            return ()
        self._last = now
        try:
            listed = self.members()
            members = sorted(members_in(listed), key=lambda name: name.name)
        except CantReadMembers as error:
            # Not swallowed: couldn't check, with the reason, once past the time limit.
            return self._unsure(None, str(error), now)
        except Exception as error:
            # Not swallowed: couldn't check, naming the error's type. Its text can hold a row's.
            return self._unsure(None, f"the client's members: {type(error).__name__}", now)
        self._sure(None)
        reports: list[RestartReport] = []
        for member in members:
            if read_stop(self.stop, Stage.INTAKE).switch is not Switch.CLEAR:
                break
            if member.name not in self.off:
                reports += self._member(member, listed, now)
        return tuple(reports)

    def _member(
        self, member: MemberName, listed: object, now: datetime
    ) -> tuple[RestartReport, ...]:
        try:
            _, part = self.parts.release_part(member)
        except Exception as error:
            # Not swallowed: couldn't check for the member, naming the error's type.
            return self._unsure(member, f"its footprint: {type(error).__name__}", now)
        if not isinstance(part, Deploys):
            self._sure(member)
            return ()
        try:
            health = self._read(part)
        except Exception as error:
            # Not swallowed: couldn't check for the member, naming the error's type.
            return self._unsure(
                member, f"the health of the app {part.app}: {type(error).__name__}", now
            )
        if health is not Answer.FAILED:
            if health is Answer.PASSED:
                self._sure(member)
                return ()
            return self._unsure(member, f"the health of the app {part.app}", now)
        try:
            standing = self._standing().get(member, _Standing())
        except Exception as error:
            # Not swallowed: couldn't check, naming the error's type. Its text can hold a row's.
            return self._unsure(member, f"the record of work: {type(error).__name__}", now)
        self._sure(member)
        if standing.by_design or standing.restart_open:
            return ()
        if sum(1 for at in standing.restarts if at > now - self.window) >= self.attempts:
            return (RestartReport(member, None),)
        fact = ReportedFact(
            member=member,
            fact=f"app {part.app} down at {now.isoformat()}",
            happened=(
                f"the app {part.app} answered its health check with a status other than 200 in"
                f" each of {TRIES} tries"
            ),
            by=REPORTER,
            at=now,
            kind=APP_DOWN.name,
            values=(("app", part.app),),
        )
        try:
            answer = something_happened(
                self.record, self.works, listed, KINDS_OF_FACT, KINDS_OF_CHANGE, fact
            )
        except Exception as error:
            # Not swallowed: couldn't check for the member, naming the error's type.
            answer = couldnt_check(f"the door raised {type(error).__name__}")
        return (RestartReport(member, answer),)

    def _read(self, part: Deploys) -> Answer:
        """Passed on the first read that passes; failed when every try failed; couldn't check
        otherwise."""
        answers = []
        for _ in range(TRIES):
            answer = self.health(part.health_host, part.health_path).answer
            if answer is Answer.PASSED:
                return answer
            answers.append(answer)
        return Answer.FAILED if all(a is Answer.FAILED for a in answers) else Answer.COULDNT_CHECK

    def _sure(self, member: MemberName | None) -> None:
        self._unsure_since.pop(member, None)
        self.looked.add(member)

    def _unsure(
        self, member: MemberName | None, what: str, now: datetime
    ) -> tuple[RestartReport, ...]:
        """Couldn't check, reported only once it has lasted past Intake's time limit."""
        since = self._unsure_since.setdefault(member, now)
        if now - since <= self.couldnt_check_after:
            return ()
        return (RestartReport(member, couldnt_check(f"{what} couldn't be checked")),)

    def _standing(self) -> dict[MemberName, _Standing]:
        """Each member's work, as the record holds it. Raises when the record can't be read."""
        found: dict[MemberName, _Standing] = {}
        for work in tuple(self.works.works()):
            entries = tuple(self.works.entries(work))
            first = first_entry(work, entries)
            if first is None:
                continue
            member = MemberName(client=first.client, name=first.member)
            was = found.get(member, _Standing())
            found[member] = _with(was, work, entries)
        return found


def _with(was: _Standing, work: str, entries: Sequence[Entry]) -> _Standing:
    place = where_it_stands(work, entries)
    is_open = place is None or not (place.finished or place.ended is not None)
    restart = restart_of(work, entries)
    asked = _asked_at(entries) if restart is not None else ()
    return _Standing(
        by_design=was.by_design or (is_open and place is not None and place.stage in BY_DESIGN_AT),
        restart_open=was.restart_open or (is_open and restart is not None),
        restarts=(*was.restarts, *asked),
    )


def _asked_at(entries: Sequence[Entry]) -> tuple[datetime, ...]:
    """When Release first had a reply to each of the work's restart asks: one for SDS's own tries,
    and one for each of the Warden's retries, which asks anew."""
    first: dict[str, datetime] = {}
    for entry in entries:
        if (
            isinstance(entry, Replied)
            and entry.stage is Stage.RELEASE
            and entry.call_name.startswith(RESTART)
        ):
            first[entry.call_name] = min(entry.at, first.get(entry.call_name, entry.at))
    return tuple(first.values())
