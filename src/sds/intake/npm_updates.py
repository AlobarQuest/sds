"""Intake's first reporter: a newer release of a member's npm dependency (D-118, D-120, D-122),
and a known vulnerability in one (house rule 7).

The runner asks it on every pass, and it reads a member's dependencies once `every`
(`npm_settings.NPM_READ_EVERY`) has passed since it last did. Before each such read, it adds a fact
of its own to the member's record, with no kind, so it starts no work: that the dependencies are
read now. When a member was last read is that record's to say, so a restart neither forgets it nor
reads again early. A read that fails, or that the Warden's stop cuts short, is read again at the
next one.

For each member whose footprint names npm, it reads each direct dependency in the member's
manifest with the version its lock file locks, and asks the npm registry module for the
dependency's latest release. A release later than the locked version is reported, by the registry
module, through the "something happened" door, as a fact of the kind `NPM_NEWER_VERSION`, whose
rule says the kind of change from the two versions; a model never does. It also asks the module
whether the registry's advisory data names a known vulnerability in the locked version. One that
does is reported as a fact of the kind `NPM_KNOWN_VULNERABILITY`, naming the advisories, the range
they make vulnerable, and the fix, or `NO_NEW_VERSION` when none is published; its rule gives a
security patch. The same values make the same fact, so a report run again finds the work it started
and starts no other (rule 21).

What comes from the member's files is checked before it's used (rule 30): a name that isn't npm's,
or a locked version that isn't SemVer's, is couldn't check for that dependency, and the registry
isn't asked about it. A read that fails is couldn't check, naming the error's type and never its
text, and starts nothing; the runner raises each as an alert (rule 21).

Where the npm members and their locked versions come from is the caller's: `NpmDependencies` is the
contract, and the wiring joins the reader.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final, Protocol

from sds.intake.answers import IntakeAnswer, Taken, couldnt_check
from sds.intake.kinds_of_fact import KINDS_OF_FACT, NPM_KNOWN_VULNERABILITY, NPM_NEWER_VERSION
from sds.intake.something_happened import ReportedFact, something_happened
from sds.members_and_directives.kinds_of_change import KINDS_OF_CHANGE
from sds.modules.github.reader import a_dependency_name
from sds.modules.npm_registry.advisories import Vulnerability, Vulnerable
from sds.modules.npm_registry.reader import Latest, LatestAnswer
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.propose.dependency import NO_NEW_VERSION
from sds.propose.proposal_texts import IDS_SPLIT
from sds.record.member_entries import MemberName, Reported
from sds.record.member_record import MemberRecord
from sds.verify.major_version import is_a_full_version, is_later

REPORTER: Final = Actor(ActorKind.MODULE, "the npm registry module")
# The start of the name of the fact that a member's dependencies are read, before the time.
READ_AT: Final = "npm dependencies read at "


class NpmDependencies(Protocol):
    def npm_members(self) -> Sequence[MemberName]:
        """Each member whose footprint names npm. Raises when the footprints can't be read."""
        ...

    def locked_versions(self, member: MemberName) -> Mapping[str, str]:
        """Each direct dependency in the member's manifest, by name, with the version its
        lock file locks. Raises when they can't be read."""
        ...


class ReadsTheRegistry(Protocol):
    def latest(self, name: str) -> LatestAnswer: ...

    def vulnerability(self, name: str, installed: str) -> Vulnerability: ...


@dataclass(frozen=True)
class NpmReport:
    """What one report came to: Intake's answer, for a member and a dependency where it's known.
    A dependency whose name isn't npm's isn't named."""

    member: MemberName | None
    dependency: str | None
    answer: IntakeAnswer


@dataclass(kw_only=True)
class NpmReporter:
    """`members` gives the client's members, a `Portfolio` or `Unread`, as the door reads them.
    `every` is the time between two reads of a member's dependencies.
    `stop` is the Warden's stop, asked at Intake before each dependency is read, before its
    advisories are read, and again before each fact is reported: anything but clear ends the
    report, and admits no further fact (rule 35).
    `looked` holds what the last run looked at whole: each member whose dependencies it read, and
    None for the npm members' list."""

    dependencies: NpmDependencies
    registry: ReadsTheRegistry
    record: MemberRecord
    works: Record
    members: Callable[[], object]
    stop: WardensStop
    every: timedelta
    looked: set[MemberName | None] = field(default_factory=set, init=False)

    def report(self, now: datetime) -> tuple[NpmReport, ...]:
        """One report for each newer release, each known vulnerability, and each read that
        couldn't check; none for a dependency at its latest release with no known vulnerability,
        nor for a member whose dependencies aren't due to be read."""
        self.looked = set()
        try:
            npm_members = tuple(self.dependencies.npm_members())
            members = self.members()
        except Exception as error:
            # Not swallowed: couldn't check, naming the error's type. Its text can hold a secret.
            return (_couldnt(None, None, "the client's npm members couldn't be read", error),)
        self.looked.add(None)
        reports: list[NpmReport] = []
        for member in npm_members:
            if not self._may_act():
                break
            reports += self._member(member, members, now)
        return tuple(reports)

    def _may_act(self) -> bool:
        return read_stop(self.stop, Stage.INTAKE).switch is Switch.CLEAR

    def _member(self, member: MemberName, members: object, now: datetime) -> list[NpmReport]:
        try:
            if not self._due(member, now):
                return []
            started = self._read_starts(member, members, now)
        except Exception as error:
            # Not swallowed: couldn't check for the member, naming the error's type. Nothing is
            # read, since a read the record doesn't hold would be made again on every pass.
            return [_couldnt(member, None, "the member's npm reads couldn't be checked", error)]
        if started.taken is not Taken.STORED:
            return [NpmReport(member, None, started)]
        try:
            locked = dict(self.dependencies.locked_versions(member))
        except Exception as error:
            # Not swallowed: couldn't check for the member, naming the error's type.
            return [_couldnt(member, None, "the member's locked versions couldn't be read", error)]
        reports = []
        for name, version in sorted(locked.items(), key=lambda pair: str(pair[0])):
            if not self._may_act():
                return reports
            reports += self._dependency(member, name, version, members, now)
        if self._may_act():
            self.looked.add(member)
        return reports

    def _due(self, member: MemberName, now: datetime) -> bool:
        """Whether `every` has passed since the member's record last says its dependencies were
        read. A time after now, from a clock that was wrong, holds nothing back."""
        reads = (
            entry.at
            for entry in self.record.entries(member)
            if type(entry) is Reported and entry.kind is None and entry.fact.startswith(READ_AT)
        )
        last = max((at for at in reads if at <= now), default=None)
        return last is None or now >= last + self.every

    def _read_starts(self, member: MemberName, members: object, now: datetime) -> IntakeAnswer:
        fact = ReportedFact(
            member=member,
            fact=f"{READ_AT}{now.isoformat()}",
            happened="the member's npm dependencies are read, and the registry asked about each",
            by=REPORTER,
            at=now,
        )
        return self._to_the_door(fact, members)

    def _dependency(
        self, member: MemberName, name: object, locked: object, members: object, now: datetime
    ) -> list[NpmReport]:
        try:
            name = a_dependency_name(name)
        except ValueError:
            # Not swallowed: couldn't check, in fixed words that don't repeat the name.
            return [NpmReport(member, None, couldnt_check("a dependency's name isn't npm's"))]
        if type(locked) is not str or not is_a_full_version(locked):
            reason = "the locked version isn't a full SemVer version"
            return [NpmReport(member, name, couldnt_check(reason))]
        reports = [self._newer(member, name, locked, members, now)]
        if self._may_act():
            reports.append(self._vulnerable(member, name, locked, members, now))
        return [report for report in reports if report is not None]

    def _newer(
        self, member: MemberName, name: str, locked: str, members: object, now: datetime
    ) -> NpmReport | None:
        latest = self.registry.latest(name)
        if latest.answer is Latest.COULDNT_CHECK or latest.version is None:
            return NpmReport(member, name, couldnt_check(latest.reason))
        if not is_later(locked, latest.version) or not self._may_act():
            return None
        fact = ReportedFact(
            member=member,
            fact=f"npm {name} {locked} to {latest.version}",
            happened=f"npm's latest release of {name}, {latest.version}, is later than {locked}",
            by=REPORTER,
            at=now,
            kind=NPM_NEWER_VERSION.name,
            values=(("dependency", name), ("locked", locked), ("latest", latest.version)),
        )
        return self._reported(fact, name, members)

    def _vulnerable(
        self, member: MemberName, name: str, installed: str, members: object, now: datetime
    ) -> NpmReport | None:
        found = self.registry.vulnerability(name, installed)
        if found.answer is Vulnerable.COULDNT_CHECK:
            return NpmReport(member, name, couldnt_check(found.reason))
        if found.answer is not Vulnerable.VULNERABLE or not self._may_act():
            return None
        advisories = IDS_SPLIT.join(found.advisories)
        fixed = found.fixed or NO_NEW_VERSION
        fix = f"fixed in {fixed}" if found.fixed else "no fix published"
        fact = ReportedFact(
            member=member,
            fact=f"npm {name} {installed} advisories {advisories}, {fix}",
            happened=(
                f"npm's advisory data names a known vulnerability in {name} {installed}: "
                f"advisories {advisories}, vulnerable range {found.vulnerable}, {fix}"
            ),
            by=REPORTER,
            at=now,
            kind=NPM_KNOWN_VULNERABILITY.name,
            values=(
                ("dependency", name),
                ("installed", installed),
                ("advisories", advisories),
                ("vulnerable", found.vulnerable),
                ("fixed", fixed),
            ),
        )
        return self._reported(fact, name, members)

    def _reported(self, fact: ReportedFact, name: str, members: object) -> NpmReport:
        return NpmReport(fact.member, name, self._to_the_door(fact, members))

    def _to_the_door(self, fact: ReportedFact, members: object) -> IntakeAnswer:
        return something_happened(
            self.record, self.works, members, KINDS_OF_FACT, KINDS_OF_CHANGE, fact
        )


def _couldnt(member: MemberName | None, name: str | None, what: str, error: Exception) -> NpmReport:
    return NpmReport(member, name, couldnt_check(f"{what}: {type(error).__name__}"))
