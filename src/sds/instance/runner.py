"""The runner: one process, one loop. Each pass runs the reporters, steps each work through the
conveyor, and runs the work alarm; then the loop waits the set time (`PASS_EVERY`) and runs the
next, until the loop's `ending` is set. A request to end is honored between works: the pass runs no
further reporter, steps no further work, sends the alarm for only the works it stepped to an alert,
which a later pass might not raise again, and is the last. `finish` then waits for the work off the
loop to end, the alerts' sends included, and keeps the replies that are done. Work the process is
ended in the middle of is safe to run again at the next start (rule 21).

Only one runner acts on a record: `sds.instance.one_runner` holds its lock, and runs this.

The Warden's stop is read on every pass, and again before each lane starts (rule 35). Read at
Intake, anything but clear holds the reporters, so no fact enters, one set in the middle of a pass
holds the lanes after it, and a reporter asks it again before each dependency and each fact; each
step reads it again for its own stage, so no work acts. Sending an alert isn't acting, so the alarm,
and each lane that only alerts under it, runs whatever the stop says. House rule 4's is one: it
tells of an app that's down, and asks the stop itself right before each restart. A stop that's
missing or can't be read is an alert too. A pass never waits out a model's attempt, a backup's ask,
or any other call outside the instance: each runs off the loop (`sds.instance.off_the_loop`), so the
loop goes on reading the stop, stepping the other works, and running the lanes and the alarm. A
pass looks at no work at its end (`Place.at_its_end`), but at one this runner looked at before it
ended, until its alerts are closed and no reply to it is under way. So a pass takes no longer as
finished works add up. A launch one of them left is still raised in every pass. A
call's reply is kept at the work's first step once it's done, and a reporter's reports at the first
pass, even under the stop, since an ask already sent can't be taken back.

The runner tells `Wired`'s `RunnerHealth` of each pass that finished, each read of the stop, and
each lane the stop holds, so the health answer and the heartbeat see a pass that hangs.

Nothing waits silently (rule 21). A pass that raises is logged and sent as an alert, and the loop
goes on to the next. A reporter that raises is logged and alerted, and the pass goes on to the
works. A step that raises, or a work the alarm can't read, is logged and alerted for its work, and
the other works go on. Every alert goes through the wiring's `AlertBook`
(`sds.instance.alert_book`): one that couldn't be sent is tried again in every pass, and one whose
condition is still open is sent again only after the set time. So the runner tells the book what
each part of a pass found open: a part that was looked at whole closes what it no longer finds,
whose alert the book resolves, and one that couldn't be, such as a step under the stop, closes
nothing. An expiry happened once, so the book isn't told of it, and it stays open for a person to
close. A condition is found again after a restart, but for one: a version that expired at Decide,
since the next step ends its work. So that step waits until alert-hub has the alert, and a runner
that finds an expired version whose work hasn't ended raises it first. A report that couldn't check,
or that Intake refused, is an alert, and so are a known vulnerability in a member's dependency that
SDS doesn't fix (house rule 7), an app that's down, one whose restarts are past their limit (house
rule 4), and a member whose last good backup is older than a night (house rule 5). An app's alert is
resolved once the app is back, and raised anew once house rule 4 is on again for its member. Each
telling of an exposed credential SDS can't rotate is an alert
when the Warden is told too, and so is a client's own secret past its rotation age. An exposed
secret SDS rotates is an alert from the report until its rotation ends with the new value in use,
which resolves it, also after a restart. Change Manager's credential that isn't put back, or whose
check doesn't pass in time, is an alert that stays open until the check passes. So is a night the
instance's own record wasn't backed up, until a backup is stored. Each alert is one of
`runner_alerts.RunnerAlert`'s, and its message names the work or the member; its key is the same for
the same condition, so alert-hub counts it again as a repeat. Every log line is one JSON object on
stdout (Code Brain 3), and names an error by its type, never its text, which can hold a secret (Code
Brain 5, 8). An error that says why in SDS's own words (`sds.orchestrator.says_why`), raised by a
pass, a reporter, a read, or a step, is named with those reasons too.
"""

import threading
from collections.abc import Callable, Hashable, Mapping, Sequence
from datetime import datetime
from functools import partial
from typing import Final, cast

import structlog

from sds.checks.result import Answer as CheckAnswer
from sds.decide.expiry import expired_and_not_ended
from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL, WARDENS_SECRETS
from sds.instance.acting import EndingError
from sds.instance.alarm import AT_ITS_END, Answer, Condition, WorkAnswer
from sds.instance.alert_keys import (
    alarm_key,
    backup_key,
    client_age_key,
    credential_key,
    down_key,
    exposed_rotation_key,
    exposure_key,
    not_stored_key,
    pass_key,
    read_key,
    record_backup_key,
    report_key,
    reporter_key,
    restart_key,
    rotation_key,
    step_key,
    stop_key,
    vulnerability_key,
)
from sds.instance.credential_lane import CredentialReport
from sds.instance.off_the_loop import KeepsReports, NotConnectedYetError, the_loop
from sds.instance.record_backup_lane import Night, RecordBackupReport
from sds.instance.reporting import Looked, NamedLane
from sds.instance.runner_alerts import RunnerAlert, report_alert, send_alert
from sds.instance.wiring import Report, Wired
from sds.intake.answers import Taken
from sds.intake.backup_lane import BackupMissed, BackupReport
from sds.intake.client_ages_lane import ClientAgeReport
from sds.intake.exposed_rotations_lane import ExposedRotationReport
from sds.intake.exposure_lane import ExposureReport
from sds.intake.npm_reports import KnownVulnerability, NpmReport
from sds.intake.restart_lane import AppBack, AppDown, OnAgain, RestartReport
from sds.intake.rotation_lane import RotationReport
from sds.modules.alert_hub.alert import RESOLVED
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.entries import LaunchLeft
from sds.orchestrator.exposures import is_an_exposure
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.says_why import named, why_raised
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import StopReading, Switch, read_stop
from sds.record.records_own import is_the_records_own

LOG = structlog.get_logger(__name__)

# A step that moves the work, runs a stage, or takes a reply is followed by another in the same
# pass; any other waits for the next pass. A work takes at most this many steps in one pass.
GOING_ON: Final = frozenset({StepKind.MOVED, StepKind.RAN, StepKind.REPLIED})
MOST_STEPS: Final = 100
# The last step of a work at its end.
ENDS: Final = frozenset({StepKind.CANCELLED, StepKind.CLOSED, StepKind.FINISHED})
EXPIRY_NOT_RAISED: Final = "the proposal version expired, and alert-hub hasn't its alert yet"
# The conditions the alarm reads from the record, whatever the step said.
FROM_THE_RECORD: Final = frozenset({Condition.PAST_LIMIT, Condition.LAUNCH_LEFT})
# The parts of a pass whose alerts the book is told of, beside each lane, work, step, and read.
A_PASS: Final = "pass"
THE_STOP: Final = "stop"
# What the reports of the record's own backup are about.
THE_RECORD: Final = "the instance's own record"
ATTEMPT_ENDED: Final = "a model's attempt ended between sends, since the runner is asked to end"


class Runner:
    """`clock` gives the time, with a zone. `wait` waits the seconds it's given, and says whether
    the loop is to end; by default, it waits on the loop's `ending`. `connected` raises unless the
    record has a connection the loop can use now; it's asked at the start of each pass."""

    def __init__(
        self,
        wired: Wired,
        clock: Callable[[], datetime],
        *,
        wait: Callable[[float], bool] | None = None,
        connected: Callable[[], None] = lambda: None,
    ) -> None:
        self._wired = wired
        self._clock = clock
        self._wait = wait
        self._ending = threading.Event()
        self._passes = 0
        self._connected = connected
        # The works this runner has looked at for an expiry, and those whose alert isn't sent.
        self._looked_at: set[str] = set()
        self._expiries_to_raise: set[str] = set()
        # The works this runner stepped that it isn't done with: each may have an alert open, or a
        # reply still to keep, whether or not it has ended since.
        self._not_done_with: set[str] = set()
        # The dependency that each alert of the npm lane's this runner raised is about, by its key.
        self._dependencies: dict[str, str] = {}

    def run(self, ending: threading.Event) -> None:
        self._ending = ending
        wait = self._wait or ending.wait
        while not ending.is_set():
            self._guarded_pass()
            if ending.is_set() or wait(self._wired.every):
                break
        LOG.info("the runner ended")

    def _guarded_pass(self) -> None:
        finished = False
        try:
            with the_loop():
                self._connected()
                self.one_pass()
            self._wired.sender.now_open(A_PASS, (), whole=True)
            finished = True
        except Exception as error:
            # Not swallowed: `_raised` logs it and raises it as an alert, and the loop goes on to
            # the next pass.
            self._raised(
                "a pass raised",
                error,
                pass_key(self._wired.instance),
                RunnerAlert.PASS_RAISED,
                f"A pass of the instance's runner raised {named(error)}.",
                A_PASS,
            )
        self._wired.sender.end_of_pass()
        if finished:
            self._wired.health.pass_finished()

    def finish(self) -> None:
        """Once the loop has ended: wait for the work off it to end, then keep each reply that's
        done, so what it cost and did is in the record, and the next runner doesn't ask again."""
        self._wired.background.wait_until_idle()
        for work in sorted(self._not_done_with):
            try:
                self._wired.orchestrator.keep_a_finished_reply(work, self._clock())
            except Exception as error:
                # Not swallowed: logged by its type. The next runner asks again, and raises what
                # it meets.
                if _is_the_ending(error):
                    LOG.info(ATTEMPT_ENDED, work=work)
                else:
                    _log_raised("a reply couldn't be kept", error, work=work)

    def one_pass(self) -> None:
        wired = self._wired
        if self._passes == 0:
            self._read_every_work()
        self._run_the_reporters()
        ended, works = self._works()
        # Each pass starts at the next work, so the same work isn't always the last to ask for a
        # place off the loop, and none waits for one without end (rule 21).
        first = self._passes % len(works) if works else 0
        works = works[first:] + works[:first]
        self._passes += 1
        steps = self._step_each(works)
        if self._ending.is_set():
            works = [work for work, step in steps.items() if step.alert]
        elif ended:
            self._raise_the_launches_left(ended)
        entered = [work for work in works if self._has_entered(work)]
        steps = {work: step for work, step in steps.items() if work in entered}
        # Read now, after the steps, so no work has arrived where it stands later than this.
        answers = wired.alarm.run(self._clock(), entered, steps)
        for answer in answers:
            if answer.answer is Answer.ALERTED:
                if answer.condition is Condition.EXPIRED:
                    self._expiries_to_raise.discard(answer.work)
            elif answer.answer is not Answer.NOTHING_TO_RAISE:
                LOG.error(
                    "the alarm couldn't raise a work",
                    answer=answer.answer.value,
                    work=answer.work,
                    reason=answer.reason,
                )
        for work in entered:
            answered = [answer for answer in answers if answer.work == work]
            step = steps.get(work)
            whole = self._alarm_answered(work, answered, step)
            if whole and step is not None and step.kind in ENDS and not step.a_reply_may_come:
                self._not_done_with.discard(work)
                self._looked_at.discard(work)
        LOG.info("a pass ran", works=len(works), at_their_end=len(ended))

    def _read_every_work(self) -> None:
        """The first list reads every work. So it's made before the lanes run, since each one off
        the loop would make it too."""
        try:
            self._works()
        except Exception as error:
            # Not swallowed: logged. The lanes run and the stop is asked all the same, and the
            # pass's own list, after them, raises.
            _log_raised("the works couldn't be read before the lanes ran", error)

    def _works(self) -> tuple[dict[str, tuple[LaunchLeft, ...]], list[str]]:
        """The works at their end that this runner is done with, each with its launches left, and
        every other work, by name."""
        works = self._wired.works
        try:
            found = works.gists(AT_ITS_END, _moves)
        except NotConnectedYetError:
            raise
        except Exception as error:
            # Not swallowed: logged. One work may be what can't be read, so each is looked at on its
            # own, which raises that one and goes on with the others. When it's the record, the list
            # raises too.
            _log_raised("the works couldn't be read together", error)
            found = dict.fromkeys(filter(_moves, works.works()))
        self._not_done_with &= found.keys()
        self._looked_at &= found.keys()
        self._expiries_to_raise &= found.keys()
        ended = {
            work: left
            for work, left in found.items()
            if isinstance(left, tuple) and work not in self._not_done_with
        }
        return ended, sorted(found.keys() - ended.keys())

    def _raise_the_launches_left(self, ended: Mapping[str, Sequence[LaunchLeft]]) -> None:
        for work, left in ended.items():
            if left:
                self._alarm_answered(work, self._wired.alarm.launches_left(work, left), None)

    def _alarm_answered(self, work: str, answers: Sequence[WorkAnswer], step: Step | None) -> bool:
        """Tell the book which of the work's conditions are open, and raise what the alarm couldn't
        raise itself: a work it couldn't check, or an alert it had no key for. Some conditions are
        read from the record, and the others are what a step said: one that raised, or that the stop
        held, says nothing of the condition an earlier one gave. While a change is held, each time
        it was raised stays open. Whether the book now knows all that's open of the work."""
        keyed = [(answer.key, answer.condition) for answer in answers if answer.key is not None]
        stands = [key for key, condition in keyed if condition in FROM_THE_RECORD]
        said = [
            key
            for key, condition in keyed
            if condition not in FROM_THE_RECORD and condition is not Condition.EXPIRED
        ]
        unraised = [
            answer
            for answer in answers
            if answer.key is None and answer.answer is not Answer.NOTHING_TO_RAISE
        ]
        whole = not unraised
        self._wired.sender.now_open(("stands", work), stands, whole=whole)
        whole = whole and step is not None and step.kind is not StepKind.HELD
        still_held = step is not None and step.kind is StepKind.CHANGE_HELD
        self._wired.sender.now_open(("said", work), said, whole=whole and not still_held)
        key = alarm_key(self._wired.instance, work)
        for answer in unraised:
            message = f"The work alarm has no answer for {work}: {answer.reason}."
            self._alert(key, RunnerAlert.ALARM_COULDNT_CHECK, message)
        self._wired.sender.now_open(("alarm", work), [key] if unraised else [], whole=True)
        return whole

    def _run_the_reporters(self) -> None:
        """Run each lane. The Warden's stop is asked before each: while it holds them, run only
        those that only alert under it, and keep the reports of any other's run under way."""
        stop = self._ask_the_stop(None)
        for lane in self._wired.reporters:
            stop = self._ask_the_stop(stop)
            held = stop.switch is not Switch.CLEAR and not lane.only_alerts
            self._wired.health.lane_held(lane.name, held)
            if held:
                if isinstance(lane.reporter, KeepsReports):
                    finished = cast(Callable[[], Sequence[Report]], lane.reporter.finished)
                    self._report(lane, finished)
            elif not self._ending.is_set():
                self._report(lane, partial(lane.reporter.report, self._clock()))

    def _ask_the_stop(self, before: StopReading | None) -> StopReading:
        """What the Warden's stop answers now, logged and raised when it isn't what it answered
        `before` in this pass."""
        held = read_stop(self._wired.stop, Stage.INTAKE)
        self._wired.health.stop_read(held.switch)
        if held != before:
            self._stop_was_read(held)
        return held

    def _stop_was_read(self, held: StopReading) -> None:
        """Log a stop that holds the lanes, and raise one that's missing or can't be read."""
        if held.switch is not Switch.CLEAR:
            LOG.info("the Warden's stop holds the reporters", reason=held.reason)
        key = stop_key(self._wired.instance)
        unreadable = held.switch is Switch.UNREADABLE
        if unreadable:
            message = f"It counts as a stop, so the instance acts on nothing: {held.reason}."
            self._alert(key, RunnerAlert.STOP_UNREADABLE, message)
        self._wired.sender.now_open(THE_STOP, [key] if unreadable else [], whole=True)

    def _step_each(self, works: Sequence[str]) -> dict[str, Step]:
        """Each work's last step in this pass, but for one whose step raised, until the process is
        asked to end."""
        steps: dict[str, Step] = {}
        for work in works:
            if self._ending.is_set():
                break
            self._not_done_with.add(work)
            step = self._step(work)
            if step is not None:
                steps[work] = step
        return steps

    def _report(self, lane: NamedLane[Report], report: Callable[[], Sequence[Report]]) -> None:
        try:
            reports = report()
        except Exception as error:
            # Not swallowed: `_raised` logs it and raises it as an alert, and the pass goes on to
            # step the works and run the alarm.
            self._raised(
                "a reporter raised",
                error,
                reporter_key(self._wired.instance, lane.name),
                RunnerAlert.REPORTER_RAISED,
                f"A reporter of the instance's runner, {lane.name}, raised {named(error)}.",
                (lane.name, None),
                lane=lane.name,
            )
            return
        self._reported(lane, reports)

    def _has_entered(self, work: str) -> bool:
        """Whether the work has entered the flow, for the alarm. A work whose record can't be read
        is logged and alerted, and left out, so the alarm still runs for every other work."""
        try:
            entries = self._wired.orchestrator.record.entries(work)
            entered = where_it_stands(work, entries) is not None
        except Exception as error:
            # Not swallowed: `_raised` logs it and raises it as an alert for the work.
            self._raised(
                "a work couldn't be read",
                error,
                read_key(self._wired.instance, work),
                RunnerAlert.READ_FAILED,
                f"The record of {work} couldn't be read for the alarm: {named(error)}.",
                ("read", work),
                work=work,
            )
            return False
        self._wired.sender.now_open(("read", work), (), whole=True)
        return entered

    def _step(self, work: str) -> Step | None:
        """The work's last step in this pass, or None when a step raised. A work whose version
        expired isn't stepped until alert-hub has the expiry's alert, which the alarm sends."""
        try:
            if self._expiry_to_raise(work):
                return Step(StepKind.EXPIRED, EXPIRY_NOT_RAISED)
            for _ in range(MOST_STEPS):
                step = self._wired.orchestrator.step(work, self._clock())
                if step.kind is StepKind.EXPIRED:
                    self._expiries_to_raise.add(work)
                if step.kind in GOING_ON:
                    # The work went on, so what an earlier step said of it isn't so any more.
                    self._wired.sender.now_open(("said", work), (), whole=True)
                if step.kind not in GOING_ON or self._ending.is_set():
                    break
        except Exception as error:
            # Not swallowed: `_raised` logs it and raises it as an alert for the work. The step may
            # have added the expiry all the same, so the next one looks.
            self._looked_at.discard(work)
            self._raised(
                "a step raised",
                error,
                step_key(self._wired.instance, work),
                RunnerAlert.STEP_RAISED,
                f"A step of {work} raised {named(error)}.",
                ("step", work),
                work=work,
            )
            return None
        self._wired.sender.now_open(("step", work), (), whole=True)
        return step

    def _expiry_to_raise(self, work: str) -> bool:
        """Whether the work's version expired and its alert isn't known to be sent. The record is
        read for it once, since a runner before this one may have added the expiry."""
        if work not in self._looked_at:
            entries = self._wired.orchestrator.record.entries(work)
            place = where_it_stands(work, entries)
            if place is not None and expired_and_not_ended(place, entries):
                self._expiries_to_raise.add(work)
            self._looked_at.add(work)
        return work in self._expiries_to_raise

    def _reported(self, lane: NamedLane[Report], reports: Sequence[Report]) -> None:
        """Raise what a run of the lane reported, and tell the book what's open of each subject the
        run looked at whole. A run that reported anything had its lists read, so nothing it raises
        before them, such as an error of its own, is open. An exposure's alerts are about no other
        subject, so only its lane's own `Looked` says it looked at every notice. A subject with a
        report that couldn't check wasn't looked at whole, and none was when what couldn't be
        checked may be any subject's. Of a member's npm dependencies, only the alerts of those that
        couldn't be checked stay as they were."""
        raised: dict[Hashable, list[str]] = {}
        exposures = any(isinstance(report, ExposureReport) for report in reports)
        looked: set[Hashable] = {None} if reports and not exposures else set()
        unsure: set[Hashable] = set()
        unchecked: dict[Hashable, set[str]] = {}
        for report in reports:
            if isinstance(report, Looked):
                looked.add(report.subject)
                continue
            subject, key = self._raised_by(report)
            if key is not None:
                raised.setdefault(subject, []).append(key)
            if _looked_whole(report):
                looked.add(subject)
            if _couldnt_check(report):
                unsure.add(subject)
            if isinstance(report, NpmReport):
                unchecked.setdefault(subject, set()).update(report.unchecked)
        looked = set() if None in unsure else looked - unsure
        for subject in looked | raised.keys():
            names = unchecked.get(subject, set())
            self._wired.sender.now_open(
                (lane.name, subject),
                raised.get(subject, []),
                whole=subject in looked,
                unchecked=[key for key, name in self._dependencies.items() if name in names],
            )

    def _raised_by(self, report: Report) -> tuple[Hashable, str | None]:
        """What the report is about, and the key of the alert it raised, or None for none."""
        if isinstance(report, RestartReport):
            return report.member, self._restart_reported(report)
        if isinstance(report, AppDown):
            return report.member, self._app_down_reported(report)
        if isinstance(report, AppBack | OnAgain):
            self._app_alert_over(report)
            return report.member, None
        if isinstance(report, RotationReport):
            return report.secret, self._rotation_reported(report)
        if isinstance(report, BackupReport | BackupMissed):
            return report.member, self._backup_reported(report)
        if isinstance(report, ExposureReport | ExposedRotationReport):
            return self._exposed_reported(report)
        if isinstance(report, ClientAgeReport):
            return report.secret, self._client_age_reported(report)
        if isinstance(report, CredentialReport):
            return CHANGE_MANAGER_CREDENTIAL, self._credential_reported(report)
        if isinstance(report, RecordBackupReport):
            return THE_RECORD, self._record_backup_reported(report)
        assert isinstance(report, NpmReport | KnownVulnerability)
        return report.member, self._npm_reported(report)

    def _npm_reported(self, report: NpmReport | KnownVulnerability) -> str | None:
        """The npm lane's report: a stored fact is logged; couldn't check and a refusal are each an
        alert, keyed by the member and the dependency, and so is a vulnerability, by its own key."""
        if isinstance(report, KnownVulnerability):
            return self._vulnerability_reported(report)
        answer = report.answer
        if answer.taken is Taken.STORED:
            LOG.info("a fact was reported", work=answer.work)
            return None
        who = "the client's members" if report.member is None else report.member.name
        about = report.dependency or "the member's dependencies"
        key = self._not_stored(
            report_key(self._wired.instance, report.member, report.dependency),
            answer.taken,
            f"The npm report on {about}, for {who}: {answer.reason}",
        )
        if report.dependency is not None:
            self._dependencies[key] = report.dependency
        return key

    def _vulnerability_reported(self, report: KnownVulnerability) -> str:
        """A known vulnerability SDS doesn't fix is an alert, keyed by the member, the dependency,
        and its version. It says why it isn't fixed."""
        name, version = report.dependency
        why = (
            "No fixed version is published."
            if report.no_fix_published
            else "SDS starts no work for it."
        )
        message = (
            f"npm's advisory data names a known vulnerability in {name} {version}, which"
            f" {report.member.name} installs. Its seriousness: {report.seriousness}. {why}"
        )
        key = vulnerability_key(self._wired.instance, report.member, name, version)
        self._dependencies[key] = name
        return self._alert(key, RunnerAlert.KNOWN_VULNERABILITY, message)

    def _restart_reported(self, report: RestartReport) -> str | None:
        """House rule 4's report: a stored fact is logged; past the limit, couldn't check, and a
        refusal are each an alert, keyed by the member."""
        answer = report.answer
        if answer is not None and answer.taken is Taken.STORED:
            LOG.info("an app down was reported", work=answer.work)
            return None
        who = "the client's members" if report.member is None else report.member.name
        key = restart_key(self._wired.instance, report.member)
        if answer is None:
            message = f"The app of {who} is down, and its restarts are past their limit."
            return self._alert(key, RunnerAlert.RESTARTS_PAST_THE_LIMIT, message)
        message = f"House rule 4's report for {who}: {answer.reason}"
        return self._not_stored(key, answer.taken, message)

    def _app_down_reported(self, report: AppDown) -> str:
        """A member's app that's down is always an alert, keyed by the member. It says what SDS does
        about it."""
        message = (
            f"The app {report.app} of {report.member.name} failed its health check in every try."
            f" {report.then.value}."
        )
        return self._alert(
            down_key(self._wired.instance, report.member), RunnerAlert.APP_DOWN, message
        )

    def _app_alert_over(self, report: AppBack | OnAgain) -> None:
        """A member's app that's back resolves its alert, so the next time it goes down notifies the
        Warden again. So does house rule 4 on again: the alert says that it's off, and the app
        that's still down is told as new, with what SDS does now."""
        if isinstance(report, AppBack):
            message = f"The app {report.app} of {report.member.name} answered since it was down."
        else:
            message = f"House rule 4 is on again for {report.member.name}."
        key = down_key(self._wired.instance, report.member)
        send_alert(self._wired.sender, key, RunnerAlert.APP_DOWN, message, RESOLVED)

    def _rotation_reported(self, report: RotationReport) -> str | None:
        """House rule 2's report: none for a secret within its age, a stored fact is logged, and
        couldn't check and a refusal are each an alert, keyed by the secret. A secret past its age
        is one alert, whatever became of its rotation, which the message says."""
        answer = report.answer
        if answer is None:
            return None
        stored = answer.taken is Taken.STORED
        if stored:
            LOG.info("a secret to rotate was reported", work=answer.work)
        if report.past and report.secret is not None:
            came = "Its rotation is open" if stored else f"SDS isn't rotating it: {answer.reason}"
            return self._alert(
                client_age_key(self._wired.instance, report.secret),
                RunnerAlert.SECRET_PAST_ITS_AGE,
                f"SDS's own secret {report.secret} is past its rotation age. {came}",
            )
        if stored:
            return None
        about = report.secret or "the client's secrets"
        message = f"House rule 2's report for {about}: {answer.reason}"
        key = rotation_key(self._wired.instance, report.secret)
        return self._not_stored(key, answer.taken, message)

    def _backup_reported(self, report: BackupReport | BackupMissed) -> str | None:
        """House rule 5's report: a stored fact is logged; a missed night, couldn't check, and a
        refusal are each an alert, keyed by the member."""
        who = "the client's members" if report.member is None else report.member.name
        key = backup_key(self._wired.instance, report.member)
        if isinstance(report, BackupMissed):
            message = (
                f"{who} has had no good backup since {report.since.isoformat()}, more than a"
                " night and the grace ago."
            )
            return self._alert(key, RunnerAlert.BACKUP_MISSED, message)
        answer = report.answer
        if answer.taken is Taken.STORED:
            LOG.info("a member's backup was reported", work=answer.work)
            return None
        message = f"House rule 5's report for {who}: {answer.reason}"
        return self._not_stored(key, answer.taken, message)

    def _exposed_reported(
        self, report: ExposureReport | ExposedRotationReport
    ) -> tuple[Hashable, str | None]:
        if isinstance(report, ExposureReport):
            return None, self._exposure_reported(report)
        return report.work, self._exposed_rotation_reported(report)

    def _exposure_reported(self, report: ExposureReport) -> str | None:
        """A telling is logged: the lane has already raised it to the Warden when the Warden is
        told. A notice that couldn't check is an alert, keyed by the notice."""
        if report.number is None:
            key = exposure_key(self._wired.instance, report.work)
            message = f"An exposed credential's notice {report.work}: {report.reason}"
            return self._not_stored(key, Taken.COULDNT_CHECK, message)
        LOG.info(
            "an exposed credential was told",
            work=report.work,
            number=report.number,
            warden=report.warden,
        )
        return None

    def _exposed_rotation_reported(self, report: ExposedRotationReport) -> str | None:
        """An exposed secret whose rotation is open is an alert, keyed by the work, and
        resolved once the rotation is over."""
        key = exposed_rotation_key(self._wired.instance, report.work)
        alert = RunnerAlert.EXPOSED_AND_ROTATING
        if report.over:
            message = (
                f"SDS's own secret {report.secret} was exposed, and its rotation ended with the new"
                f" value in use. The work is {report.work}."
            )
            send_alert(self._wired.sender, key, alert, message, RESOLVED)
            return None
        does = "SDS rotates it at once"
        if report.waits:
            does = f"SDS isn't rotating it now: {report.waits}"
        message = f"SDS's own secret {report.secret} is exposed. {does}. The work is {report.work}."
        return self._alert(key, alert, message)

    def _client_age_reported(self, report: ClientAgeReport) -> str | None:
        """A secret SDS doesn't rotate that's past its age is an alert, and so is one whose age
        couldn't check; each keyed by the secret."""
        if report.answer is CheckAnswer.PASSED:
            return None
        key = client_age_key(self._wired.instance, report.secret)
        theirs = report.secret not in WARDENS_SECRETS
        whose = "the client's" if theirs else "SDS's"
        if report.answer is CheckAnswer.FAILED and report.changed is not None:
            alert, who = RunnerAlert.WARDENS_SECRET_PAST_ITS_AGE, "the Warden"
            if theirs:
                alert, who = (
                    RunnerAlert.CLIENTS_SECRET_PAST_ITS_AGE,
                    "the Warden or the client",
                )
            message = (
                f"{report.secret}, {whose} own secret, last changed at"
                f" {report.changed.isoformat()}, its rotation age or more ago. Only {who} can"
                " rotate it."
            )
            return self._alert(key, alert, message)
        message = f"The age of {whose} own secret {report.secret}: {report.reason}"
        return self._not_stored(key, Taken.COULDNT_CHECK, message)

    def _credential_reported(self, report: CredentialReport) -> str | None:
        """Change Manager's credential not put back, or not known to work in time, is an alert,
        keyed by which."""
        if report.raise_it is None:
            return None
        key = credential_key(self._wired.instance, report.raise_it)
        message = (
            "Change Manager may not reach the instance. Of its credential for the instance's paths:"
            f" {report.raise_it}. The instance tries again at the lane's next run."
        )
        return self._alert(key, RunnerAlert.CREDENTIAL_NOT_KNOWN_TO_WORK, message)

    def _record_backup_reported(self, report: RecordBackupReport) -> str | None:
        """A good night is no alert; a missed one is, and so is a refusal, and either couldn't
        check."""
        if report.night is Night.GOOD:
            return None
        key = record_backup_key(self._wired.instance)
        if report.night is Night.MISSED:
            last = report.last_good
            since = (
                "has never had a good backup"
                if last is None
                else f"was last backed up for the night of {last.isoformat()}, more than a night"
                " and the grace ago"
            )
            message = f"The instance's own record {since}. The instance asks again within the hour."
            return self._alert(key, RunnerAlert.RECORD_BACKUP_MISSED, message)
        taken = Taken.REFUSED if report.night is Night.REFUSED else Taken.COULDNT_CHECK
        message = f"The backup of the instance's own record: {report.reason}"
        return self._not_stored(key, taken, message)

    def _not_stored(self, key: str, taken: Taken, message: str) -> str:
        return self._alert(not_stored_key(key, taken), report_alert(taken), message)

    def _raised(
        self,
        event: str,
        error: Exception,
        key: str,
        alert: RunnerAlert,
        message: str,
        group: Hashable,
        **fields: str,
    ) -> None:
        """Log what was raised, and raise it as an alert, by the error's type and the reasons it
        says in SDS's own words, never its text. `group` is the part of the pass that raised. A
        connection still being opened is only logged: a
        later pass finds it open, or raises why it didn't open."""
        if isinstance(error, NotConnectedYetError):
            LOG.info("the loop waits for a connection to the record", **fields)
            return
        if _is_the_ending(error):
            LOG.info(ATTEMPT_ENDED, **fields)
            return
        _log_raised(event, error, **fields)
        self._alert(key, alert, message)
        self._wired.sender.now_open(group, [key], whole=False)

    def _alert(self, key: str, alert: RunnerAlert, message: str) -> str:
        """Raise the alert, and give its key."""
        send_alert(self._wired.sender, key, alert, message)
        return key


def _moves(work: str) -> bool:
    """Whether the work moves through the flow: neither an exposure's notice nor what the
    record holds of itself does."""
    return not (is_an_exposure(work) or is_the_records_own(work))


def _looked_whole(report: Report) -> bool:
    """Whether the report says all that's open of its subject, when nothing of it couldn't check.
    Change Manager's credential's alerts stay open until its check passes, those of the record's own
    backup until one is stored, those of a secret's age until its age is known, and an exposed
    secret's until its rotation is over."""
    if isinstance(report, CredentialReport):
        return report.works
    if isinstance(report, RecordBackupReport):
        return report.night is Night.GOOD
    if isinstance(report, RotationReport):
        return report.past or report.answer is None
    if isinstance(report, ExposedRotationReport):
        return report.over
    return isinstance(report, ClientAgeReport)


def _couldnt_check(report: Report) -> bool:
    """Whether the report says that something of its subject couldn't be checked, for a lane whose
    `looked` doesn't leave such a subject out itself, as the npm lane's and the exposed
    credentials' do. The npm lane's reports name the dependencies that couldn't be."""
    if isinstance(report, ClientAgeReport):
        return report.answer is CheckAnswer.COULDNT_CHECK
    if isinstance(report, RotationReport | RestartReport | BackupReport):
        return report.answer is not None and report.answer.taken is Taken.COULDNT_CHECK
    return False


def _is_the_ending(error: Exception) -> bool:
    """Whether it's a model's attempt that ended because the runner is asked to end, which the
    conveyor raises as its station's."""
    return isinstance(error.__cause__, EndingError)


def _log_raised(event: str, error: Exception, **fields: str) -> None:
    """One log line for an error: its type, and the reasons it says in SDS's own words."""
    LOG.error(event, **fields, error=type(error).__name__, why=list(why_raised(error)))
