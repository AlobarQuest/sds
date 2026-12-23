"""The runner: one process, one loop. Each pass runs the reporters, steps each work through the
conveyor, and runs the work alarm; then the loop waits the set time (`PASS_EVERY`) and runs the
next, until the loop's `ending` is set. A request to end is honored between works: the pass runs no
further reporter, steps no further work, sends the alarm for only the works it stepped to an alert,
which a later pass might not raise again, and is the last. `finish` then waits for the work off the
loop to end, the alerts' sends included, and keeps the replies that are done. Work the process is
ended in the middle of is safe to run again at the next start (rule 21).

Only one runner acts on a record: `sds.instance.one_runner` holds its lock, and runs this.

The Warden's stop is read on every pass (rule 35). Read at Intake, anything but clear holds the
reporters, so no fact enters, and a reporter asks it again before each dependency and each fact;
each step reads it again for its own stage, so no work acts. The alarm only reports, so it runs
whatever the stop says. A pass never waits out a model's attempt, a backup's ask, or any other call
outside the instance: each runs off the loop (`sds.instance.off_the_loop`), so the loop goes on
reading the stop, stepping the other works, and running the lanes and the alarm. A call's reply is
kept at the work's first step once it's done, and a reporter's reports at the first pass, even under
the stop, since an ask already sent can't be taken back.

Nothing waits silently (rule 21). A pass that raises is logged and sent as an alert, and the loop
goes on to the next. A reporter that raises is logged and alerted, and the pass goes on to the
works. A step that raises, or a work the alarm can't read, is logged and alerted for its work, and
the other works go on. Every alert is raised again while what it says still holds, by this runner or
the next, but one: a version that expired at Decide, since the next step ends its work. So that step
waits until alert-hub has the alert, and a runner that finds an expired version whose work hasn't
ended raises it first. A report that couldn't check, or that Intake refused, is an alert, and so are
an app whose restarts are past their limit (house rule 4) and a member whose last good backup is
older than a night (house rule 5). Each telling of an exposed credential SDS can't rotate is an
alert when the Warden is told too, and so is a client's own secret past its rotation age. Each alert
is one of `runner_alerts.RunnerAlert`'s, and its message names the work or the member; its key is
the same for the same condition, so alert-hub counts it again as a repeat. Every log line is one
JSON object on stdout (Code Brain 3), and names an error by its type, never its text, which can hold
a secret (Code Brain 5, 8). An error that says why in SDS's own words (`sds.orchestrator.says_why`),
raised by a pass, a reporter, a read, or a step, is named with those reasons too.
"""

import threading
from collections.abc import Callable, Sequence
from datetime import datetime
from functools import partial
from typing import Final, cast

import structlog

from sds.checks.result import Answer as CheckAnswer
from sds.decide.expiry import expired_and_not_ended
from sds.instance.acting import EndingError
from sds.instance.alarm import Answer, Condition
from sds.instance.alert_keys import (
    backup_key,
    client_age_key,
    exposure_key,
    pass_key,
    read_key,
    report_key,
    reporter_key,
    restart_key,
    rotation_key,
    step_key,
)
from sds.instance.off_the_loop import KeepsReports, NotConnectedYetError, the_loop
from sds.instance.runner_alerts import RunnerAlert, report_alert, send_alert
from sds.instance.wiring import Report, Wired
from sds.intake.answers import Taken
from sds.intake.backup_lane import BackupMissed, BackupReport
from sds.intake.client_ages_lane import ClientAgeReport
from sds.intake.exposure_lane import ExposureReport
from sds.intake.restart_lane import RestartReport
from sds.intake.rotation_lane import RotationReport
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.exposures import is_an_exposure
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.says_why import named, why_raised
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, read_stop

LOG = structlog.get_logger(__name__)

# A step that moves the work, runs a stage, or takes a reply is followed by another in the same
# pass; any other waits for the next pass. A work takes at most this many steps in one pass.
GOING_ON: Final = frozenset({StepKind.MOVED, StepKind.RAN, StepKind.REPLIED})
MOST_STEPS: Final = 100
EXPIRY_NOT_RAISED: Final = "the proposal version expired, and alert-hub hasn't its alert yet"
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

    def run(self, ending: threading.Event) -> None:
        self._ending = ending
        wait = self._wait or ending.wait
        while not ending.is_set():
            self._guarded_pass()
            if ending.is_set() or wait(self._wired.every):
                break
        LOG.info("the runner ended")

    def _guarded_pass(self) -> None:
        try:
            with the_loop():
                self._connected()
                self.one_pass()
        except Exception as error:
            # Not swallowed: `_raised` logs it and raises it as an alert, and the loop goes on to
            # the next pass.
            self._raised(
                "a pass raised",
                error,
                pass_key(self._wired.instance),
                RunnerAlert.PASS_RAISED,
                f"A pass of the instance's runner raised {named(error)}.",
            )

    def finish(self) -> None:
        """Once the loop has ended: wait for the work off it to end, then keep each reply that's
        done, so what it cost and did is in the record, and the next runner doesn't ask again."""
        self._wired.background.wait_until_idle()
        for work in self._wired.works.works():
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
        self._run_the_reporters()
        # An exposure's notice never moves through the flow: its lane raises it.
        works = sorted(work for work in wired.works.works() if not is_an_exposure(work))
        # Each pass starts at the next work, so the same work isn't always the last to ask for a
        # place off the loop, and none waits for one without end (rule 21).
        first = self._passes % len(works) if works else 0
        works = works[first:] + works[:first]
        self._passes += 1
        steps = self._step_each(works)
        if self._ending.is_set():
            works = [work for work, step in steps.items() if step.alert]
        entered = [work for work in works if self._has_entered(work)]
        steps = {work: step for work, step in steps.items() if work in entered}
        # Read now, after the steps, so no work has arrived where it stands later than this.
        for answer in wired.alarm.run(self._clock(), entered, steps):
            if answer.answer is Answer.ALERTED:
                if answer.condition is Condition.EXPIRED:
                    self._expiries_to_raise.discard(answer.work)
                LOG.info("an alert was sent", work=answer.work, key=answer.key)
            elif answer.answer is not Answer.NOTHING_TO_RAISE:
                LOG.error(
                    "the alarm couldn't raise a work",
                    answer=answer.answer.value,
                    work=answer.work,
                    reason=answer.reason,
                )
        LOG.info("a pass ran", works=len(works))

    def _run_the_reporters(self) -> None:
        """Run each reporter, unless the Warden's stop holds them; then, only keep the reports of a
        run that was under way."""
        held = read_stop(self._wired.stop, Stage.INTAKE)
        if held.switch is not Switch.CLEAR:
            LOG.info("the Warden's stop holds the reporters", reason=held.reason)
            for reporter in self._wired.reporters:
                if isinstance(reporter, KeepsReports):
                    self._report(cast(Callable[[], Sequence[Report]], reporter.finished))
            return
        for reporter in self._wired.reporters:
            if self._ending.is_set():
                return
            self._report(partial(reporter.report, self._clock()))

    def _step_each(self, works: Sequence[str]) -> dict[str, Step]:
        """Each work's last step in this pass, but for one whose step raised, until the process is
        asked to end."""
        steps: dict[str, Step] = {}
        for work in works:
            if self._ending.is_set():
                break
            step = self._step(work)
            if step is not None:
                steps[work] = step
        return steps

    def _report(self, report: Callable[[], Sequence[Report]]) -> None:
        try:
            reports = report()
        except Exception as error:
            # Not swallowed: `_raised` logs it and raises it as an alert, and the pass goes on to
            # step the works and run the alarm.
            self._raised(
                "a reporter raised",
                error,
                reporter_key(self._wired.instance),
                RunnerAlert.REPORTER_RAISED,
                f"A reporter of the instance's runner raised {named(error)}.",
            )
            return
        self._reported(reports)

    def _has_entered(self, work: str) -> bool:
        """Whether the work has entered the flow, for the alarm. A work whose record can't be read
        is logged and alerted, and left out, so the alarm still runs for every other work."""
        try:
            return where_it_stands(work, self._wired.orchestrator.record.entries(work)) is not None
        except Exception as error:
            # Not swallowed: `_raised` logs it and raises it as an alert for the work.
            self._raised(
                "a work couldn't be read",
                error,
                read_key(self._wired.instance, work),
                RunnerAlert.READ_FAILED,
                f"The record of {work} couldn't be read for the alarm: {named(error)}.",
                work=work,
            )
            return False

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
                work=work,
            )
            return None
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

    def _reported(self, reports: Sequence[Report]) -> None:
        for report in reports:
            if isinstance(report, RestartReport):
                self._restart_reported(report)
                continue
            if isinstance(report, RotationReport):
                self._rotation_reported(report)
                continue
            if isinstance(report, BackupReport | BackupMissed):
                self._backup_reported(report)
                continue
            if isinstance(report, ExposureReport):
                self._exposure_reported(report)
                continue
            if isinstance(report, ClientAgeReport):
                self._client_age_reported(report)
                continue
            answer = report.answer
            if answer.taken is Taken.STORED:
                LOG.info("a fact was reported", work=answer.work)
                continue
            who = "the client's members" if report.member is None else report.member.name
            about = report.dependency or "the member's dependencies"
            self._alert(
                report_key(self._wired.instance, report.member, report.dependency),
                report_alert(answer.taken),
                f"The npm report on {about}, for {who}: {answer.reason}",
            )

    def _restart_reported(self, report: RestartReport) -> None:
        """House rule 4's report: a stored fact is logged; past the limit, couldn't check, and a
        refusal are each an alert, keyed by the member."""
        answer = report.answer
        if answer is not None and answer.taken is Taken.STORED:
            LOG.info("an app down was reported", work=answer.work)
            return
        who = "the client's members" if report.member is None else report.member.name
        key = restart_key(self._wired.instance, report.member)
        if answer is None:
            message = f"The app of {who} is down, and its restarts are past their limit."
            self._alert(key, RunnerAlert.RESTARTS_PAST_THE_LIMIT, message)
            return
        message = f"House rule 4's report for {who}: {answer.reason}"
        self._alert(key, report_alert(answer.taken), message)

    def _rotation_reported(self, report: RotationReport) -> None:
        """House rule 2's report: none for a secret within its age, a stored fact is logged, and
        couldn't check and a refusal are each an alert, keyed by the secret."""
        answer = report.answer
        if answer is None:
            return
        if answer.taken is Taken.STORED:
            LOG.info("a secret to rotate was reported", work=answer.work)
            return
        message = f"House rule 2's report for {report.secret}: {answer.reason}"
        key = rotation_key(self._wired.instance, report.secret)
        self._alert(key, report_alert(answer.taken), message)

    def _backup_reported(self, report: BackupReport | BackupMissed) -> None:
        """House rule 5's report: a stored fact is logged; a missed night, couldn't check, and a
        refusal are each an alert, keyed by the member."""
        who = "the client's members" if report.member is None else report.member.name
        if isinstance(report, BackupMissed):
            key = backup_key(self._wired.instance, report.member, missed=True)
            message = (
                f"The last good backup of {who} was at {report.since.isoformat()}, more than a"
                " night and the grace ago."
            )
            self._alert(key, RunnerAlert.BACKUP_MISSED, message)
            return
        answer = report.answer
        if answer.taken is Taken.STORED:
            LOG.info("a member's backup was reported", work=answer.work)
            return
        key = backup_key(self._wired.instance, report.member, missed=False)
        message = f"House rule 5's report for {who}: {answer.reason}"
        self._alert(key, report_alert(answer.taken), message)

    def _exposure_reported(self, report: ExposureReport) -> None:
        """A telling is logged: the lane has already raised it to the Warden when the Warden is
        told. A notice that couldn't check is an alert, keyed by the notice."""
        key = exposure_key(self._wired.instance, report.work)
        if report.number is None:
            message = f"An exposed credential's notice {report.work}: {report.reason}"
            self._alert(key, RunnerAlert.REPORT_COULDNT_CHECK, message)
            return
        LOG.info(
            "an exposed credential was told",
            work=report.work,
            number=report.number,
            warden=report.warden,
        )

    def _client_age_reported(self, report: ClientAgeReport) -> None:
        """A client's own secret past its age is an alert, and so is one whose age couldn't check;
        each keyed by the secret."""
        if report.answer is CheckAnswer.PASSED:
            return
        key = client_age_key(self._wired.instance, report.secret)
        if report.answer is CheckAnswer.FAILED and report.changed is not None:
            message = (
                f"The client's own secret {report.secret} last changed at"
                f" {report.changed.isoformat()}, its rotation age or more ago. Only the Warden or"
                " the client can rotate it."
            )
            self._alert(key, RunnerAlert.CLIENTS_SECRET_PAST_ITS_AGE, message)
            return
        message = f"The age of the client's own secret {report.secret}: {report.reason}"
        self._alert(key, RunnerAlert.REPORT_COULDNT_CHECK, message)

    def _raised(
        self,
        event: str,
        error: Exception,
        key: str,
        alert: RunnerAlert,
        message: str,
        **fields: str,
    ) -> None:
        """Log what was raised, and raise it as an alert, by the error's type and the reasons it
        says in SDS's own words, never its text. A connection still being opened is only logged: a
        later pass finds it open, or raises why it didn't open."""
        if isinstance(error, NotConnectedYetError):
            LOG.info("the loop waits for a connection to the record", **fields)
            return
        if _is_the_ending(error):
            LOG.info(ATTEMPT_ENDED, **fields)
            return
        _log_raised(event, error, **fields)
        self._alert(key, alert, message)

    def _alert(self, key: str, alert: RunnerAlert, message: str) -> None:
        send_alert(self._wired.sender, key, alert, message)


def _is_the_ending(error: Exception) -> bool:
    """Whether it's a model's attempt that ended because the runner is asked to end, which the
    conveyor raises as its station's."""
    return isinstance(error.__cause__, EndingError)


def _log_raised(event: str, error: Exception, **fields: str) -> None:
    """One log line for an error: its type, and the reasons it says in SDS's own words."""
    LOG.error(event, **fields, error=type(error).__name__, why=list(why_raised(error)))
