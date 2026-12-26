"""House rule 4's lane: each member's app that's down is always reported to the Warden, and it's
restarted unless a deploy or a rollback of it is acting (rules 4, 21, 30, 35). Telling acts on
nothing, so the lane runs, reads, and tells whatever the Warden's stop says.

The runner asks it on every pass, and it runs once `every` has passed since its last run. Each run
reads the client's members, then, for each one, the member's footprint Release part, and for an app
that deploys the health address it keeps, up to `TRIES` times. One read that passes is up. A reply
that isn't 200 on each try is down. Any other mix is couldn't check, which is never down: it starts
no work, and once an app has been couldn't check for longer than `couldnt_check_after`, Intake's
time limit, each run reports it as couldn't check, which the runner raises as an alert (rule 21).

An app that's down gives an `AppDown`, whatever else is true of its member, and the runner raises it
as an alert. It says what SDS does about it (`Then`). An app that's back gives an `AppBack`, which
resolves that alert, so each time an app goes down notifies the Warden. It's given at the first run
that finds the app up, after it was down or after the instance starts, and, with an `AppDown`, when
the app is down again and a restart brought it back since the last run. Couldn't check gives none.
An app still down once house rule 4 is on again for its member gives an `OnAgain` before its
`AppDown`, which ends the alert that says the rule is off, so the new one says what SDS does now.
The restart starts by reporting the fact `APP_DOWN`, by the health module, through Intake's
"something happened" door, whose rule gives a restart. None starts:

- while house rule 4 is turned off for the member, or with zero `attempts`. A setting (`off`) or
  the Warden's switch in the member's record turns it off, and either one is enough: a switch that
  says on never overrides the setting (rule 32);
- while the switch can't be read, since the app may be down by design. The lane reports that it
  couldn't check, beside the app that's down;
- while a work of the member's is acting on the app, a deploy or a rollback that SDS asked for and
  still waits on, within its stage's time limit (`sds.orchestrator.under_way`). That's read from the
  record after the app's health, since the runner steps works while the lane runs, so a deploy that
  began before or during the reads is seen. Stuck or held work, work that only waits, and a backup
  don't act;
- while a restart of it is open, at any stage, so one app has one open restart at a time;
- when `attempts` restarts of it were asked within `window` before the run, each counted from
  Release's first reply to its restart ask, so a restart closed before Release counts for none and
  each of the Warden's retries, which asks anew, counts for one. The lane reports that it's past the
  limit too, which the runner raises as an alert of its own;
- while the Warden's stop, asked at Intake once all else is read and right before each restart, is
  anything but clear (rule 35). Nothing is added to the record then, and the first run after it's
  lifted starts the restart of an app that's still down;
- while the member's own work can't be read, since it may be a deploy or a restart. The report names
  the work. A work that can't be read holds back no other member, and one that can't be said to be
  any member's holds back none: it's reported for the client's members as a whole.

The fact's name holds the app and the time of the run, so a later run that finds the app down again
after its restart ended starts a new work. What arrives from the footprint and the members' list is
checked by the door (rule 30); a reader that raises is couldn't check, naming the error's type and
never its text. The members a setting turns it off for, how often it runs, and the restarts it may
start in a window are house rule 4's settings (`restart_settings`).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Final, Protocol

from sds.checks.result import Answer
from sds.intake.answers import IntakeAnswer, couldnt_check
from sds.intake.kinds_of_fact import APP_DOWN, KINDS_OF_FACT
from sds.intake.members import CantReadMembers, members_in
from sds.intake.something_happened import ReportedFact, something_happened
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.footprint import Deploys, ReadsReleaseParts
from sds.members_and_directives.kinds_of_change import KINDS_OF_CHANGE
from sds.modules.health.answers import HealthAnswer
from sds.modules.health.call import MODULE as HEALTH
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.beside_a_restart import OnTheApp, on_the_app
from sds.orchestrator.entries import Entry, Outcome, Replied, StageLine
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.orchestrator.this_round import TRIES
from sds.record.changes_in_force import Standing, switch_of
from sds.record.member_entries import MemberName
from sds.record.member_parts import HouseRuleSwitched
from sds.record.member_record import MemberRecord
from sds.record.work_list import Gist, UnreadWork, WorkList, unread_reason
from sds.release.restart import RESTART

REPORTER: Final = Actor(ActorKind.MODULE, HEALTH)
# The house rule the lane acts under.
THE_RULE: Final = 4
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


class Then(Enum):
    """What SDS does about an app that's down, in the alert's words."""

    RESTARTED = "SDS restarts it, under house rule 4"
    TURNED_OFF = "SDS doesn't restart it: house rule 4 is turned off for the member"
    NO_ATTEMPTS = "SDS doesn't restart it: the instance's settings allow no restart"
    ACTING = "SDS doesn't restart it while a deploy or a rollback of it is under way"
    RESTART_OPEN = "SDS starts no other restart while one of it is open"
    PAST_THE_LIMIT = "SDS doesn't restart it: its restarts are past their limit"
    STOPPED = "SDS doesn't restart it while the Warden's stop is set, missing, or can't be read"
    COULDNT_CHECK = "SDS doesn't restart it now: the member's work couldn't be checked"
    SWITCH_UNREAD = (
        "SDS doesn't restart it now: whether house rule 4 is on for the member couldn't be checked"
    )


@dataclass(frozen=True)
class AppDown:
    """A member's app that failed its health check in every try."""

    member: MemberName
    app: str
    then: Then


@dataclass(frozen=True)
class AppBack:
    """A member's app that has answered since it was last down, or that's up at the first run after
    the instance starts, when no one knows whether it was reported down before."""

    member: MemberName
    app: str


@dataclass(frozen=True)
class OnAgain:
    """House rule 4 is on again for a member whose app is down, and the app's alert may still say
    that it's off."""

    member: MemberName


# What SDS does when whether the app's restarts are past their limit wasn't asked.
LIMIT_NOT_ASKED: Final = frozenset(
    {Then.ACTING, Then.RESTART_OPEN, Then.COULDNT_CHECK, Then.SWITCH_UNREAD}
)

type LaneReport = RestartReport | AppDown | AppBack | OnAgain


@dataclass(frozen=True)
class _Standing:
    """What the record holds of one member's work: whether any is acting on its app, whether a
    restart is open, when Release asked each of its restarts, how many brought the app back, and
    the works that can't be read: the member's, and those that can't be said to be anyone's."""

    acting: bool
    restart_open: bool
    restarts: tuple[datetime, ...]
    came_back: int
    unread: tuple[UnreadWork, ...]
    unread_of_anyone: tuple[UnreadWork, ...]


@dataclass(kw_only=True)
class RestartLane:
    """`members` gives the client's members, a `Portfolio` or `Unread`, as the door reads them.
    `health` reads one host and path once. `off` names the members a setting turns house rule 4 off
    for. `limits` are the stages' time limits, which bound how long a deploy or a rollback counts as
    acting. `_up` holds the members whose app was up when it was last known, and `_came_back` how
    many restarts brought each one's app back, when it was last down. After the instance starts both
    are empty, so an app that's down then, and that a restart ever brought back, notifies again:
    twice is better than never. `_said_off` holds whether each member's alert, if one is open, says
    that house rule 4 is off. After the instance starts that isn't known, so for a member whose rule
    was ever switched on again it's taken to. `looked` holds what the last run looked at whole: each
    member whose app it could check, and, for one that's down, its restarts' limit too; and None for
    the members' list. An app that was down when it was last known, and that the footprint no longer
    names, isn't looked at. `_unread` holds each member with work that couldn't be read when it was
    last read, and None for work that may be anyone's: each run reads it again, and reports it until
    it can be read, also once the app is back."""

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
    limits: TimeLimits
    _last: datetime | None = field(default=None, init=False)
    _unsure_since: dict[MemberName | None, datetime] = field(default_factory=dict, init=False)
    _unread: set[MemberName | None] = field(default_factory=set, init=False)
    _up: set[MemberName] = field(default_factory=set, init=False)
    _came_back: dict[MemberName, int] = field(default_factory=dict, init=False)
    _said_off: dict[MemberName, bool] = field(default_factory=dict, init=False)
    looked: set[MemberName | None] = field(default_factory=set, init=False)

    def report(self, now: datetime) -> tuple[LaneReport, ...]:
        """For each app that's down, an `AppDown`, and what came of its restart; for one that's
        back, an `AppBack`; for one that couldn't check past Intake's time limit, that; none for an
        app that's still up."""
        self.looked = set()
        if self._last is not None and now < self._last + self.every:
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
        reports: list[LaneReport] = []
        for member in members:
            reports += self._member(member, listed, now)
        return (*reports, *self._still_unread(None))

    def _member(self, member: MemberName, listed: object, now: datetime) -> tuple[LaneReport, ...]:
        try:
            _, part = self.parts.release_part(member)
        except Exception as error:
            # Not swallowed: couldn't check for the member, naming the error's type.
            return self._unsure(member, f"its footprint: {type(error).__name__}", now)
        if not isinstance(part, Deploys):
            self._sure(member)
            if member in self._came_back and member not in self._up:
                self.looked.discard(member)
            return self._still_unread(member)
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
                back = () if member in self._up else (AppBack(member, part.app),)
                self._up.add(member)
                self._said_off[member] = False
                return (*back, *self._still_unread(member))
            return self._unsure(member, f"the health of the app {part.app}", now)
        return self._down(member, part.app, listed, now)

    def _down(
        self, member: MemberName, app: str, listed: object, now: datetime
    ) -> tuple[LaneReport, ...]:
        """The app's down: that, always, after an `AppBack` when a restart brought it back since the
        last run, and what came of its restart."""
        self._up.discard(member)
        try:
            standing = self._standing(member, now)
        except Exception as error:
            # Not swallowed: the app is reported down, and its work as couldn't check, naming the
            # error's type. Its text can hold a row's.
            unsure = self._unsure(member, f"the record of work: {type(error).__name__}", now)
            if unsure:
                self._unread.add(member)
            return (AppDown(member, app, Then.COULDNT_CHECK), *unsure)
        self._sure(member)
        self._was_read(member, standing.unread)
        self._was_read(None, standing.unread_of_anyone)
        switch = switch_of(self.record, member, THE_RULE)
        then = self._then(standing, self._is_off(member, switch), now)
        if then in LIMIT_NOT_ASKED:
            self.looked.discard(member)
        known = self._came_back.get(member, 0)
        self._came_back[member] = max(standing.came_back, known)
        back = (AppBack(member, app),) if standing.came_back > known else ()
        # An `AppBack` ends the open alert already, so what follows it says nothing of the old one.
        over = back or self._on_again(member, switch, then)
        if back or not isinstance(switch, Unread):
            self._said_off[member] = then is Then.TURNED_OFF
        down = (*over, AppDown(member, app, then))
        if standing.unread:
            return (*down, RestartReport(member, couldnt_check(unread_reason(standing.unread))))
        if then is Then.SWITCH_UNREAD and isinstance(switch, Unread):
            return (*down, RestartReport(member, couldnt_check(switch.reason)))
        if then is Then.PAST_THE_LIMIT:
            return (*down, RestartReport(member, None))
        if then is not Then.RESTARTED:
            return down
        return (*down, RestartReport(member, self._start(member, app, listed, now)))

    def _is_off(
        self, member: MemberName, switch: Standing[HouseRuleSwitched] | None | Unread
    ) -> bool | Unread:
        if member.name in self.off:
            return True
        return switch if isinstance(switch, Unread) else not (switch is None or switch.in_force)

    def _on_again(
        self,
        member: MemberName,
        switch: Standing[HouseRuleSwitched] | None | Unread,
        then: Then,
    ) -> tuple[OnAgain, ...]:
        """An `OnAgain` when the member's open alert may say the rule is off, and it's on now."""
        if then is Then.TURNED_OFF or isinstance(switch, Unread):
            return ()
        was_switched = switch is not None
        return (OnAgain(member),) if self._said_off.get(member, was_switched) else ()

    def _then(self, standing: _Standing, off: bool | Unread, now: datetime) -> Then:
        if off is True:
            return Then.TURNED_OFF
        if not self.attempts:
            return Then.NO_ATTEMPTS
        if off is not False:
            return Then.SWITCH_UNREAD
        if standing.unread:
            return Then.COULDNT_CHECK
        if standing.acting:
            return Then.ACTING
        if standing.restart_open:
            return Then.RESTART_OPEN
        if sum(1 for at in standing.restarts if at > now - self.window) >= self.attempts:
            return Then.PAST_THE_LIMIT
        # Asked last, right before the restart starts.
        if read_stop(self.stop, Stage.INTAKE).switch is not Switch.CLEAR:
            return Then.STOPPED
        return Then.RESTARTED

    def _start(self, member: MemberName, app: str, listed: object, now: datetime) -> IntakeAnswer:
        """Intake's answer for the fact that the app's down, whose rule gives its restart."""
        fact = ReportedFact(
            member=member,
            fact=f"app {app} down at {now.isoformat()}",
            happened=(
                f"the app {app} answered its health check with a status other than 200 in"
                f" each of {TRIES} tries"
            ),
            by=REPORTER,
            at=now,
            kind=APP_DOWN.name,
            values=(("app", app),),
        )
        try:
            return something_happened(
                self.record, self.works, listed, KINDS_OF_FACT, KINDS_OF_CHANGE, fact
            )
        except Exception as error:
            # Not swallowed: couldn't check for the member, naming the error's type.
            return couldnt_check(f"the door raised {type(error).__name__}")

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

    def _was_read(self, whose: MemberName | None, unread: Sequence[UnreadWork]) -> None:
        if unread:
            self._unread.add(whose)
        else:
            self._unread.discard(whose)

    def _still_unread(self, whose: MemberName | None) -> tuple[RestartReport, ...]:
        """Couldn't check, while the work that couldn't be read when it was last read still can't.
        Nothing is read when it could be."""
        if whose not in self._unread:
            return ()
        try:
            found = self.works.gists(RESTARTS).values()
        except Exception as error:
            # Not swallowed: couldn't check, naming the error's type. Its text can hold a row's.
            why = f"the record of work: {type(error).__name__} couldn't be checked"
            return (RestartReport(whose, couldnt_check(why)),)
        unread = [
            each
            for each in found
            if isinstance(each, UnreadWork)
            and (each.is_anyones if whose is None else each.member == whose)
        ]
        self._was_read(whose, unread)
        return (RestartReport(whose, couldnt_check(unread_reason(unread))),) if unread else ()

    def _standing(self, member: MemberName, now: datetime) -> _Standing:
        """The member's work, as the record holds it. Raises when the record can't be read."""
        acting = restart_open = False
        restarts: list[datetime] = []
        came_back = 0
        unread: list[UnreadWork] = []
        for its in self.works.gists(RESTARTS).values():
            if isinstance(its, UnreadWork):
                # Another member's work, or a rotation, holds nothing back here. The runner raises
                # each work it can't read, by name, on every pass.
                if its.may_be_of(member):
                    unread.append(its)
                continue
            if its.on_the_app.member != member:
                continue
            if not its.on_the_app.is_a_restart:
                acting = acting or its.on_the_app.is_acting(self.limits, now)
                continue
            restart_open = restart_open or its.is_open
            restarts += its.asked_at
            came_back += its.brought_it_back
        return _Standing(
            acting=acting,
            restart_open=restart_open,
            restarts=tuple(restarts),
            came_back=came_back,
            unread=tuple(each for each in unread if not each.is_anyones),
            unread_of_anyone=tuple(each for each in unread if each.is_anyones),
        )


def _is_open(work: str, entries: Sequence[Entry]) -> bool:
    place = where_it_stands(work, entries)
    return place is None or not (place.finished or place.ended is not None)


def _brought_it_back(entries: Sequence[Entry]) -> bool:
    """Whether the restart's work has Release's done line, which says the app answered after it."""
    return any(
        isinstance(entry, StageLine)
        and (entry.stage, entry.outcome) == (Stage.RELEASE, Outcome.DONE)
        for entry in entries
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


@dataclass(frozen=True)
class _Work:
    """What the lane needs of one work: what it asked of the app, and, read as a restart, whether
    it's open, when Release asked it, and whether it brought the app back."""

    on_the_app: OnTheApp
    is_open: bool
    asked_at: tuple[datetime, ...]
    brought_it_back: bool


def _work(work: str, entries: Sequence[Entry]) -> _Work:
    return _Work(
        on_the_app(work, entries),
        _is_open(work, entries),
        _asked_at(entries),
        _brought_it_back(entries),
    )


RESTARTS: Final = Gist("a member's work, as house rule 4's lane reads it", _work)
