"""Intake's first reporter: a newer release of a member's npm dependency (D-118, D-120, D-122),
and a known vulnerability in one (house rule 7).

The runner asks it on every pass, and it reads a member's dependencies once `every`
(`npm_settings.NPM_READ_EVERY`) has passed since it last did. Before each such read, it adds a fact
of its own to the member's record, with no kind, so it starts no work: that the dependencies are
read now. When a member was last read is that record's to say, so a restart neither forgets it nor
reads again early. A read that fails, or that the Warden's stop cuts short, is read again at the
next one.

While Update is off for a member, by its onboarding in force, nothing of the member's is read or
reported, a known vulnerability included. Whether it's on that can't be read is couldn't check, and
nothing is read. Neither is a look at the member, so what was told of it before stays open.

For each other member whose footprint names npm, it reads what the member's lock file installs, and
asks the npm registry module for the latest release of each dependency the member's manifest names.
A release later than the locked version is reported, by the registry module, through the "something
happened" door, as a fact of the kind `NPM_NEWER_VERSION`, whose rule says the kind of change from
the two versions; a model never does. Then it looks for known vulnerabilities in everything the lock
file installs (`npm_vulnerabilities`). The same values make the same fact, so a report run again
finds the work it started and starts no other (rule 21).

A move to a new version that Make can't handle is refused here, before the client is asked to
approve it: the toolchain module's own reading of the manifest says so, as it would at Make. It
starts no work, and the runner raises it as an alert, a known vulnerability's in place of a newer
release's.

What comes from the member's files is checked before it's used (rule 30): a name that isn't npm's,
or a locked version that isn't SemVer's, is couldn't check for that dependency, and the registry
isn't asked about it. A read that fails is couldn't check, naming the error's type and never its
text, and starts nothing; the runner raises each as an alert (rule 21).

Where the npm members and their dependencies come from is the caller's: `NpmDependencies` is the
contract, and the wiring joins the reader.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import partial
from typing import Final, Protocol

from sds.intake.answers import IntakeAnswer, Taken, couldnt_check
from sds.intake.kinds_of_fact import KINDS_OF_FACT, NPM_NEWER_VERSION
from sds.intake.npm_reports import (
    KnownVulnerability,
    NpmReport,
    cant_update,
    is_a_cant_update,
    raised,
)
from sds.intake.npm_vulnerabilities import NOT_A_VERSION, ReadsAdvisories, VulnerabilityLook
from sds.intake.something_happened import ReportedFact, something_happened
from sds.members_and_directives.feature_in_force import FeatureInForce, FeatureIs
from sds.members_and_directives.kinds_of_change import KINDS_OF_CHANGE
from sds.modules.github.installed import LockedDependency
from sds.modules.github.reader import a_dependency_name
from sds.modules.npm_registry.advisories import can_be_asked
from sds.modules.npm_registry.reader import Latest, LatestAnswer
from sds.modules.toolchain.npm import MembersDependencies, Refusal
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.record.member_entries import MemberName, Reported
from sds.record.member_record import MemberRecord
from sds.verify.major_version import is_later

REPORTER: Final = Actor(ActorKind.MODULE, "the npm registry module")
# The start of the name of the fact that a member's dependencies are read, before the time.
READ_AT: Final = "npm dependencies read at "
ALIASED: Final = "it's installed by an alias, so no newer release of it is looked for"


class NpmDependencies(Protocol):
    def npm_members(self) -> Sequence[MemberName]:
        """Each member whose footprint names npm. Raises when the footprints can't be read."""
        ...

    def update(self, member: MemberName) -> FeatureInForce:
        """Whether Update is on for the member."""
        ...

    def installed(self, member: MemberName) -> MembersDependencies:
        """What the member's lock file installs, and why Make can't update a direct dependency, for
        each it can't. Raises when they can't be read."""
        ...


class ReadsTheRegistry(ReadsAdvisories, Protocol):
    def latest(self, name: str) -> LatestAnswer: ...


@dataclass(kw_only=True)
class NpmReporter:
    """`members` gives the client's members, a `Portfolio` or `Unread`, as the door reads them.
    `every` is the time between two reads of a member's dependencies.
    `stop` is the Warden's stop, asked at Intake before each dependency is read, before each batch
    of advisories is, and again before each fact is reported: anything but clear ends the report,
    and admits no further fact (rule 35), also when the stop is clear again before the run ends.
    `looked` holds what the last run looked at whole: each member whose dependencies it read, and
    the registry answered for, its newer releases and its known vulnerabilities
    (`npm_vulnerabilities`), and None for the npm members' list. A dependency the registry can't be
    asked about doesn't keep its member out: its report says so (`NpmReport.unchecked`). One that
    can't be named does, since it may be any of them. A member whose Update is off isn't looked at.
    `_held` says that the stop ended the run."""

    dependencies: NpmDependencies
    registry: ReadsTheRegistry
    record: MemberRecord
    works: Record
    members: Callable[[], object]
    stop: WardensStop
    every: timedelta
    looked: set[MemberName | None] = field(default_factory=set, init=False)
    _held: bool = field(default=False, init=False)

    def report(self, now: datetime) -> tuple[NpmReport | KnownVulnerability, ...]:
        """One report for each newer release, each known vulnerability, and each read that
        couldn't check; none for a dependency at its latest release with no known vulnerability,
        nor for a member whose dependencies aren't due to be read."""
        self.looked, self._held = set(), False
        try:
            npm_members = tuple(self.dependencies.npm_members())
            members = self.members()
        except Exception as error:
            # Not swallowed: couldn't check, naming the error's type. Its text can hold a secret.
            return (raised(None, None, "the client's npm members couldn't be read", error),)
        self.looked.add(None)
        reports: list[NpmReport | KnownVulnerability] = []
        for member in npm_members:
            if not self._may_act():
                break
            reports += self._member(member, members, now)
        return tuple(reports)

    def _may_act(self) -> bool:
        self._held = self._held or read_stop(self.stop, Stage.INTAKE).switch is not Switch.CLEAR
        return not self._held

    def _member(
        self, member: MemberName, members: object, now: datetime
    ) -> list[NpmReport | KnownVulnerability]:
        try:
            update = self.dependencies.update(member)
            if update.answer is FeatureIs.COULDNT_CHECK:
                why = f"whether Update is on for the member couldn't be read: {update.reason}"
                return [NpmReport(member, None, couldnt_check(why))]
            if update.answer is FeatureIs.OFF or not self._due(member, now):
                return []
            started = self._read_starts(member, members, now)
        except Exception as error:
            # Not swallowed: couldn't check for the member, naming the error's type. Nothing is
            # read, since a read the record doesn't hold would be made again on every pass.
            return [raised(member, None, "the member's npm reads couldn't be checked", error)]
        if started.taken is not Taken.STORED:
            return [NpmReport(member, None, started)]
        try:
            dependencies = self.dependencies.installed(member)
        except Exception as error:
            # Not swallowed: couldn't check for the member, naming the error's type.
            return [raised(member, None, "the member's dependencies couldn't be read", error)]
        door = partial(self._to_the_door, members=members)
        newer, newer_whole = self._newer_releases(member, dependencies, door, now)
        look = VulnerabilityLook(
            registry=self.registry,
            may_act=self._may_act,
            door=door,
            by=REPORTER,
            member=member,
            now=now,
        )
        found = look.look(dependencies)
        if newer_whole and found.whole and self._may_act():
            self.looked.add(member)
        # A refused patch and a refused newer release would raise the one alert the runner keeps for
        # a dependency: the patch's says more, and what the client changes is the same.
        patches = {
            each.dependency
            for each in found.reports
            if isinstance(each, NpmReport) and is_a_cant_update(each)
        }
        kept = [
            each for each in newer if not (is_a_cant_update(each) and each.dependency in patches)
        ]
        return [*kept, *found.reports]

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

    def _newer_releases(
        self,
        member: MemberName,
        dependencies: MembersDependencies,
        door: Callable[[ReportedFact], IntakeAnswer],
        now: datetime,
    ) -> tuple[list[NpmReport], bool]:
        """A report for each direct dependency with a newer release, and for each that couldn't be
        checked for one; and whether each one asked about was answered for, and each could be
        named."""
        installed = dependencies.installed
        reports = [
            NpmReport(member, name, couldnt_check(ALIASED)) for name in sorted(installed.aliased)
        ]
        whole = True
        for name, version in sorted(installed.direct.items()):
            if not self._may_act():
                break
            try:
                locked = LockedDependency(a_dependency_name(name), version)
            except ValueError:
                # Not swallowed: couldn't check, in fixed words that don't repeat the name.
                reports.append(
                    NpmReport(member, None, couldnt_check("a dependency's name isn't npm's"))
                )
                whole = False
                continue
            if not can_be_asked(locked):
                reports.append(NpmReport(member, name, couldnt_check(NOT_A_VERSION)))
                continue
            newer = self._newer(member, locked, dependencies.refused.get(name), door, now)
            if newer is not None:
                reports.append(newer)
                whole = whole and newer.answer.taken is not Taken.COULDNT_CHECK
        return reports, whole

    def _newer(
        self,
        member: MemberName,
        dependency: LockedDependency,
        refusal: Refusal | None,
        door: Callable[[ReportedFact], IntakeAnswer],
        now: datetime,
    ) -> NpmReport | None:
        name, locked = dependency
        latest = self.registry.latest(name)
        if latest.answer is Latest.COULDNT_CHECK or latest.version is None:
            return NpmReport(member, name, couldnt_check(latest.reason))
        if not is_later(locked, latest.version) or not self._may_act():
            return None
        if refusal is not None:
            return cant_update(member, name, "a newer release", refusal)
        fact = ReportedFact(
            member=member,
            fact=f"npm {name} {locked} to {latest.version}",
            happened=f"npm's latest release of {name}, {latest.version}, is later than {locked}",
            by=REPORTER,
            at=now,
            kind=NPM_NEWER_VERSION.name,
            values=(("dependency", name), ("locked", locked), ("latest", latest.version)),
        )
        return NpmReport(member, name, door(fact))

    def _to_the_door(self, fact: ReportedFact, members: object) -> IntakeAnswer:
        return something_happened(
            self.record, self.works, members, KINDS_OF_FACT, KINDS_OF_CHANGE, fact
        )
