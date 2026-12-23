"""The lane that raises each exposed credential SDS can't rotate, at once and then at its interval,
until the client marks it rotated (rule 24; the model's "Secrets": "An exposed credential SDS
can't rotate"; rule 21).

On each run, for each exposure's notice (`sds.orchestrator.exposures`) the client hasn't marked
rotated, it adds the instance's next `ToldOfExposure`: the first at once, and each after it once the
interval has passed since the last. Change Manager shows the client each one from the record. When
the Warden is told, the alert is sent first (`raise_to_warden`), and the telling is kept only once
it was sent: a send that fails keeps nothing and is couldn't check, so the next run raises it
again, and an alert sent twice has one key, which alert-hub counts as a repeat (rule 21). The
interval is the member's own setting, or the instance's; the Warden is told unless the instance's
switch is off or the member is named in `exposure_warden_not_told_for`
(`sds.intake.exposure_settings`). A notice with its mark adds nothing, so nothing is raised after
the client marks it. SDS stops nothing.

The Warden's stop is asked before each telling's alert, and again before its entry is added (rule
35). Anything but clear ends the run there with nothing more added, and the next run goes on.

A telling's name is its number, so a run asked again after a telling was kept adds nothing (rule
21). A notice whose entries can't be read, or that the record can't add a telling to, is couldn't
check for that notice, and the runner raises it as an alert. Each report names the secret by the
store's name, and never its value: the notice's name holds the fact's own name, which the door
refused if it held a secret's shape (rule 23).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sds.intake.exposure import ExposureWorks
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.exposures import Exposure, ToldOfExposure, exposure_of, is_an_exposure
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.record.member_entries import MemberName


class _StoppedError(Exception):
    """The Warden's stop isn't clear, so the run adds nothing more."""


@dataclass(frozen=True, kw_only=True)
class ExposureReport:
    """A telling the lane added, its number, and whether the Warden is told; or couldn't check for
    the notice, with its reason, when `number` is None. `secret` and `member` are the notice's,
    when it could be read."""

    work: str
    secret: str | None
    member: str | None
    number: int | None
    warden: bool
    reason: str = ""


@dataclass(kw_only=True)
class ExposureLane:
    """`by` is the instance, which tells. `raise_to_warden` sends the Warden's alert for a telling
    and says whether it was sent. `stop` is the Warden's stop, asked at Intake. `every_for` holds a
    member's own interval. `looked` holds None once a run has looked at every notice."""

    works: ExposureWorks
    by: Actor
    raise_to_warden: Callable[[ExposureReport], bool]
    stop: WardensStop
    every: timedelta
    every_for: Mapping[str, timedelta] = field(default_factory=dict)
    tells_the_warden: bool = True
    warden_not_told_for: frozenset[str] = frozenset()
    looked: set[MemberName | None] = field(default_factory=set, init=False)

    def __post_init__(self) -> None:
        if type(self.by) is not Actor or self.by.kind is not ActorKind.INSTANCE:
            raise ValueError("an exposure is told by the instance")
        for interval in (self.every, *self.every_for.values()):
            if type(interval) is not timedelta or interval <= timedelta(0):
                raise ValueError("an exposure's interval is a positive time")

    def report(self, now: datetime) -> tuple[ExposureReport, ...]:
        self.looked = set()
        reports: list[ExposureReport] = []
        try:
            for work in tuple(self.works.works()):
                report = self._report(work, now)
                if report is not None:
                    reports.append(report)
        except _StoppedError:
            # Not swallowed: the Warden's stop ends the run, and `looked` says it wasn't whole.
            return tuple(reports)
        self.looked.add(None)
        return tuple(reports)

    def _check_the_stop(self) -> None:
        if read_stop(self.stop, Stage.INTAKE).switch is not Switch.CLEAR:
            raise _StoppedError

    def _report(self, work: str, now: datetime) -> ExposureReport | None:
        if not is_an_exposure(work):
            return None
        try:
            exposure = exposure_of(work, tuple(self.works.entries(work)))
        except Exception as error:
            # Not swallowed: the notice is couldn't check, naming the error's type, never its text.
            return _couldnt_check(work, f"its entries can't be read: {type(error).__name__}")
        if exposure is None:
            return _couldnt_check(work, "it holds no exposed credential of its own")
        if exposure.marked is not None or not self._due(exposure, now):
            return None
        self._check_the_stop()
        exposed = exposure.exposed
        warden = self.tells_the_warden and exposed.member not in self.warden_not_told_for
        number = exposure.told[-1].number + 1 if exposure.told else 1
        report = ExposureReport(
            work=work, secret=exposed.secret, member=exposed.member, number=number, warden=warden
        )
        if warden and not self.raise_to_warden(report):
            return _couldnt_check(work, "the Warden's alert wasn't sent; the next run raises it")
        self._check_the_stop()
        told = ToldOfExposure(
            work=work, stage=Stage.INTAKE, round=1, by=self.by, at=now, number=number, warden=warden
        )
        try:
            self.works.add(told)
        except Exception as error:
            # Not swallowed: the notice is couldn't check, naming the error's type, never its text.
            return _couldnt_check(
                work, f"the record didn't take its telling: {type(error).__name__}"
            )
        return report

    def _due(self, exposure: Exposure, now: datetime) -> bool:
        if not exposure.told:
            return True
        member = exposure.exposed.member
        every = self.every if member is None else self.every_for.get(member, self.every)
        return now >= exposure.told[-1].at + every


def _couldnt_check(work: str, reason: str) -> ExposureReport:
    return ExposureReport(
        work=work, secret=None, member=None, number=None, warden=True, reason=reason
    )
