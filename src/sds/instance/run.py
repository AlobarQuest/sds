"""The runner: one process, one loop. Each pass runs the reporters, steps each work through the
conveyor, and runs the work alarm; then the loop waits the set time (`PASS_EVERY`) and runs the
next, until SIGTERM, which ends it after the pass it's in.

The Warden's stop is read on every pass (rule 35). Read at Intake, anything but clear holds the
reporters, so no fact enters, and a reporter asks it again before each dependency and each fact;
each step reads it again for its own stage, so no work acts. The alarm only reports, so it runs
whatever the stop says.

Nothing waits silently (rule 21). A pass that raises is logged and sent as an alert, and the loop
goes on to the next. A reporter that raises is logged and alerted, and the pass goes on to the
works. A step that raises, or a work the alarm can't read, is logged and alerted for its work, and
the other works go on. A report that couldn't check, or that Intake refused, is an alert. Each
alert's title is fixed, and its message names the work or the member; its key is the same for the
same condition, so alert-hub counts it again as a repeat. Every log line is one JSON object on
stdout (Code Brain 3), and names an error by its type alone, never its text, which can hold a
secret (Code Brain 5, 8).

`main` is the console script `sds-instance`: it reads the settings file `--settings` names and
refuses to start on a bad one, naming it, with exit code 2 (rule 20); a part that refuses a value
as it's built is refused the same way, named by the error's type. Otherwise it builds the
outside parts (`sds.instance.outside`) on the placed Bitwarden token and the Warden's stop file
(`sds.instance.places`), wires the instance, and runs the loop until SIGTERM, then exits 0.
"""

import argparse
import signal
import threading
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import structlog

from sds.identity_and_secrets.https_sender import HttpsSender, no_redirect_opener
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.alarm import Answer
from sds.instance.alert_keys import pass_key, read_key, report_key, reporter_key, step_key
from sds.instance.outside import outside_parts
from sds.instance.places import BITWARDEN_TOKEN_FILE, WARDENS_STOP_FILE
from sds.instance.settings import SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.wiring import Reporter, Wired, wire
from sds.intake.answers import Taken
from sds.intake.npm_updates import NpmReport
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send
from sds.modules.bitwarden.sdk import real_sdk
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, read_stop

LOG = structlog.get_logger(__name__)

# A step that moves the work, runs a stage, or takes a reply is followed by another in the same
# pass; any other waits for the next pass. A work takes at most this many steps in one pass.
GOING_ON: Final = frozenset({StepKind.MOVED, StepKind.RAN, StepKind.REPLIED})
MOST_STEPS: Final = 100
REFUSES_TO_START: Final = 2


class Runner:
    """`clock` gives the time, with a zone. `wait` waits the seconds it's given, and says whether
    the loop is to end; by default, it waits on the loop's `ending`."""

    def __init__(
        self,
        wired: Wired,
        clock: Callable[[], datetime],
        *,
        wait: Callable[[float], bool] | None = None,
    ) -> None:
        self._wired = wired
        self._clock = clock
        self._wait = wait

    def run(self, ending: threading.Event) -> None:
        wait = self._wait or ending.wait
        while not ending.is_set():
            self._guarded_pass()
            if ending.is_set() or wait(self._wired.every):
                break
        LOG.info("the runner ended")

    def _guarded_pass(self) -> None:
        try:
            self.one_pass()
        except Exception as error:
            # Not swallowed: logged and raised as an alert, by the error's type alone, and the
            # loop goes on to the next pass.
            kind = type(error).__name__
            LOG.error("a pass raised", error=kind)
            self._alert(
                pass_key(self._wired.instance),
                "critical",
                "An instance's pass raised",
                f"A pass of the instance's runner raised {kind}.",
            )

    def one_pass(self) -> None:
        now = self._clock()
        wired = self._wired
        held = read_stop(wired.stop, Stage.INTAKE)
        if held.switch is Switch.CLEAR:
            for reporter in wired.reporters:
                self._report(reporter, now)
        else:
            LOG.info("the Warden's stop holds the reporters", reason=held.reason)
        works = sorted(wired.works.works())
        steps = {work: step for work in works if (step := self._step(work, now)) is not None}
        entered = [work for work in works if self._has_entered(work)]
        steps = {work: step for work, step in steps.items() if work in entered}
        for answer in wired.alarm.run(now, entered, steps):
            if answer.answer is Answer.ALERTED:
                LOG.info("an alert was sent", work=answer.work, key=answer.key)
            elif answer.answer is not Answer.NOTHING_TO_RAISE:
                LOG.error(
                    f"the alarm {answer.answer.value}", work=answer.work, reason=answer.reason
                )
        LOG.info("a pass ran", works=len(works))

    def _report(self, reporter: Reporter, now: datetime) -> None:
        try:
            reports = reporter.report(now)
        except Exception as error:
            # Not swallowed: logged and raised as an alert, by the error's type alone, and the
            # pass goes on to step the works and run the alarm.
            kind = type(error).__name__
            LOG.error("a reporter raised", error=kind)
            self._alert(
                reporter_key(self._wired.instance),
                "critical",
                "An instance's reporter raised",
                f"A reporter of the instance's runner raised {kind}.",
            )
            return
        self._reported(reports)

    def _has_entered(self, work: str) -> bool:
        """Whether the work has entered the flow, for the alarm. A work whose record can't be read
        is logged and alerted, and left out, so the alarm still runs for every other work."""
        try:
            return where_it_stands(work, self._wired.orchestrator.record.entries(work)) is not None
        except Exception as error:
            # Not swallowed: logged and raised as an alert for the work, by the error's type alone.
            kind = type(error).__name__
            LOG.error("a work couldn't be read", work=work, error=kind)
            self._alert(
                read_key(self._wired.instance, work),
                "critical",
                "An instance couldn't read a work",
                f"The record of {work} couldn't be read for the alarm: {kind}.",
            )
            return False

    def _step(self, work: str, now: datetime) -> Step | None:
        """The work's last step in this pass, or None when a step raised."""
        try:
            for _ in range(MOST_STEPS):
                step = self._wired.orchestrator.step(work, now)
                if step.kind not in GOING_ON:
                    break
        except Exception as error:
            # Not swallowed: logged and raised as an alert for the work, by the error's type alone.
            kind = type(error).__name__
            LOG.error("a step raised", work=work, error=kind)
            self._alert(
                step_key(self._wired.instance, work),
                "critical",
                "An instance's step raised",
                f"A step of {work} raised {kind}.",
            )
            return None
        return step

    def _reported(self, reports: Sequence[NpmReport]) -> None:
        for report in reports:
            answer = report.answer
            if answer.taken is Taken.STORED:
                LOG.info("a fact was reported", work=answer.work)
                continue
            who = "the client's members" if report.member is None else report.member.name
            about = report.dependency or "the member's dependencies"
            said = "couldn't check" if answer.taken is Taken.COULDNT_CHECK else "was refused"
            self._alert(
                report_key(self._wired.instance, report.member, report.dependency),
                "warning",
                f"A report {said}",
                f"The npm report on {about}, for {who}, {said}: {answer.reason}",
            )

    def _alert(self, key: str, severity: str, title: str, message: str) -> None:
        alert = Alert(key=key, severity=severity, status="firing", title=title, message=message)
        try:
            sent = self._wired.sender.send(alert)
        except Exception as error:
            # Not swallowed: logged by the error's type; there's no other way left to raise it.
            LOG.error("an alert couldn't be sent", key=key, error=type(error).__name__)
            return
        if sent.answer is Send.SENT:
            LOG.info("an alert was sent", key=key)
        else:
            LOG.error("an alert couldn't be sent", key=key, reason=sent.reason)


def until_sigterm() -> threading.Event:
    """An event that SIGTERM sets. Only the main thread can call this."""
    ending = threading.Event()
    signal.signal(signal.SIGTERM, lambda number, frame: ending.set())
    return ending


def configure_logging() -> None:
    """Each line is one JSON object on stdout, with its level and a UTC time."""
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.PrintLoggerFactory(),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sds-instance", description="Run one SDS instance.")
    parser.add_argument("--settings", type=Path, required=True, help="the configuration file")
    arguments = parser.parse_args(argv)
    configure_logging()
    try:
        settings = read_the_instances_settings(arguments.settings)
    except SettingsRefusedError as refusal:
        LOG.error("the instance refuses to start on its settings", problems=list(refusal.problems))
        return REFUSES_TO_START
    try:
        outside = outside_parts(
            settings,
            token_file=BITWARDEN_TOKEN_FILE,
            sdk=real_sdk,
            outbound=Outbound(HttpsSender(no_redirect_opener()), sleep=time.sleep),
            stop_file=WARDENS_STOP_FILE,
        )
        wired = wire(settings, outside)
    except Exception as error:
        # Not swallowed: the start is refused, logged by the error's type alone, since its text
        # can hold what a part was given.
        LOG.error("the instance couldn't build its parts", error=type(error).__name__)
        return REFUSES_TO_START
    LOG.info("the instance started")
    Runner(wired, lambda: datetime.now(UTC)).run(until_sigterm())
    return 0
