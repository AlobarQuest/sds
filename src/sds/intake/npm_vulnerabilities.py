"""A look for known vulnerabilities in everything a member's lock file installs (house rule 7).

The npm reporter (`sds.intake.npm_updates`) makes one at each read of a member. The npm registry
module is asked about every installed name and version, in batches, and each vulnerable one comes to
one of two ends, or to both when no fix is published:

- **Work.** A direct dependency is reported through the "something happened" door as a fact of the
  kind `NPM_KNOWN_VULNERABILITY`, naming the advisories, the range they make vulnerable, and the
  fix, or `NO_NEW_VERSION` when none is published; its rule says the kind of change. With no fix,
  that work stops at Propose, and its stop is told to the Warden, without the seriousness.
- **The Warden is told.** Each one SDS doesn't fix is a `KnownVulnerability`, which the runner
  raises as an alert with its seriousness: a dependency the member doesn't name itself, a direct
  one with no published fix, and a direct one no work was started for, such as one Make can't move
  to its fix.

What couldn't be checked is said, never taken as fine. A linked dependency is skipped by name, and
so is an entry whose version isn't one the registry can be asked about. For a dependency the member
doesn't name, all of a look's are said in one report, by name, so a batch that fails is one alert.

A look is `whole` when the registry answered for everything it was asked about, and every entry of
the lock file could be named. Only then is a vulnerability it didn't find known to be gone, but for
one in a dependency the registry wasn't asked about: a report names each of those
(`NpmReport.unchecked`), so only what was told of them stays open.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Final, Protocol

from sds.checks.run_check import CouldntCheckError
from sds.intake.answers import IntakeAnswer, Taken, couldnt_check
from sds.intake.kinds_of_fact import NPM_KNOWN_VULNERABILITY
from sds.intake.npm_reports import KnownVulnerability, NpmReport, cant_update
from sds.intake.something_happened import ReportedFact
from sds.members_and_directives.update_readiness import listed
from sds.modules.github.installed import Installed, LockedDependency
from sds.modules.npm_registry.advisories import (
    Batch,
    Vulnerability,
    Vulnerable,
    batches,
    can_be_asked,
)
from sds.modules.toolchain.npm import MembersDependencies
from sds.orchestrator.actors import Actor
from sds.propose.dependency import NO_NEW_VERSION
from sds.propose.proposal_texts import IDS_SPLIT
from sds.record.member_entries import MemberName

NOT_A_VERSION: Final = "the locked version isn't a full SemVer version"
LINKED: Final = "it's a linked dependency, so it's skipped, and nothing about it is checked"


class ReadsAdvisories(Protocol):
    def advisories(self, batch: Batch) -> dict[LockedDependency, Vulnerability]: ...

    def fix(self, name: str, installed: str, vulnerable: str) -> str | None:
        """Raises `CouldntCheckError` when the published versions can't be read."""
        ...


@dataclass(frozen=True)
class Found:
    reports: tuple[NpmReport | KnownVulnerability, ...]
    whole: bool


@dataclass(frozen=True, kw_only=True)
class VulnerabilityLook:
    """One look at `member`, at `now`. `may_act` asks the Warden's stop, before each batch, each
    fix's read, and each fact (rule 35). `door` reports a fact, by `by`."""

    registry: ReadsAdvisories
    may_act: Callable[[], bool]
    door: Callable[[ReportedFact], IntakeAnswer]
    by: Actor
    member: MemberName
    now: datetime

    def look(self, dependencies: MembersDependencies) -> Found:
        installed = dependencies.installed
        asked = [each for each in installed.locked if can_be_asked(each)]
        found = self._advisories(asked)
        unchecked = _never_asked(installed)
        reports: list[NpmReport | KnownVulnerability] = []
        for dependency, vulnerability in sorted(found.items(), key=lambda pair: pair[0]):
            is_direct = installed.direct.get(dependency.name) == dependency.version
            if vulnerability.answer is Vulnerable.COULDNT_CHECK and not is_direct:
                unchecked.setdefault(vulnerability.reason, set()).add(dependency.name)
            else:
                reports += self._came_to(dependency, vulnerability, dependencies, is_direct)
        whole = (
            not installed.unnamed
            and len(found) == len(asked)
            and all(each.answer is not Vulnerable.COULDNT_CHECK for each in found.values())
            and not any(_couldnt_check(each) for each in reports)
        )
        said = [f"{why}: {listed(names)}" for why, names in sorted(unchecked.items())]
        if installed.unnamed:
            said.append(f"names that aren't npm's in the lock file: {installed.unnamed}")
        if said:
            among = frozenset[str]().union(*unchecked.values())
            reports.append(replace(self._couldnt(None, "; ".join(said)), among=among))
        skipped = [self._couldnt(name, LINKED) for name in sorted(installed.linked)]
        return Found((*skipped, *reports), whole)

    def _advisories(self, asked: list[LockedDependency]) -> dict[LockedDependency, Vulnerability]:
        """What the registry says of each dependency asked about, until the stop."""
        found: dict[LockedDependency, Vulnerability] = {}
        for batch in batches(asked):
            if not self.may_act():
                break
            found |= self.registry.advisories(batch)
        return found

    def _came_to(
        self,
        dependency: LockedDependency,
        found: Vulnerability,
        dependencies: MembersDependencies,
        is_direct: bool,
    ) -> list[NpmReport | KnownVulnerability]:
        """The reports of what the registry says of one dependency."""
        if found.answer is Vulnerable.COULDNT_CHECK:
            return [self._couldnt(dependency.name, found.reason)]
        if found.answer is not Vulnerable.VULNERABLE:
            return []
        if is_direct:
            return self._direct(dependency, found, dependencies)
        return [KnownVulnerability(self.member, dependency, found.seriousness)]

    def _couldnt(self, name: str | None, reason: str) -> NpmReport:
        return NpmReport(self.member, name, couldnt_check(reason))

    def _direct(
        self, dependency: LockedDependency, found: Vulnerability, dependencies: MembersDependencies
    ) -> list[NpmReport | KnownVulnerability]:
        """The reports of a direct dependency's vulnerability. It's told as known too, unless its
        fix is published and the fix's work started."""
        name, installed = dependency
        told = KnownVulnerability(self.member, dependency, found.seriousness)
        if not self.may_act():
            return [told]
        try:
            fixed = self.registry.fix(name, installed, found.vulnerable)
        except CouldntCheckError as error:
            # Not swallowed: couldn't check, with the error's fixed words.
            return [self._couldnt(name, str(error)), told]
        refusal = dependencies.refused.get(name)
        if fixed is not None and refusal is not None:
            return [cant_update(self.member, name, "a known vulnerability's fix", refusal), told]
        if fixed is None:
            told = replace(told, no_fix_published=True)
        if not self.may_act():
            return [told]
        answer = self.door(self._fact(dependency, found, fixed))
        report = NpmReport(self.member, name, answer)
        started = fixed is not None and answer.taken is Taken.STORED
        return [report] if started else [report, told]

    def _fact(
        self, dependency: LockedDependency, found: Vulnerability, fixed: str | None
    ) -> ReportedFact:
        name, installed = dependency
        advisories = IDS_SPLIT.join(found.advisories)
        fix = "no fix published" if fixed is None else f"fixed in {fixed}"
        return ReportedFact(
            member=self.member,
            fact=f"npm {name} {installed} advisories {advisories}, {fix}",
            happened=(
                f"npm's advisory data names a known vulnerability in {name} {installed}: "
                f"advisories {advisories}, vulnerable range {found.vulnerable}, {fix}"
            ),
            by=self.by,
            at=self.now,
            kind=NPM_KNOWN_VULNERABILITY.name,
            values=(
                ("dependency", name),
                ("installed", installed),
                ("advisories", advisories),
                ("vulnerable", found.vulnerable),
                ("fixed", fixed or NO_NEW_VERSION),
            ),
        )


def _couldnt_check(report: NpmReport | KnownVulnerability) -> bool:
    return isinstance(report, NpmReport) and report.answer.taken is Taken.COULDNT_CHECK


def _never_asked(installed: Installed) -> dict[str, set[str]]:
    """The names the registry can't be asked about, by why. A direct dependency whose version isn't
    one is the reporter's own to say."""
    named = {
        each.name
        for each in installed.locked
        if not can_be_asked(each) and installed.direct.get(each.name) != each.version
    }
    found = {NOT_A_VERSION: named, "the lock file gives no version": set(installed.unread)}
    return {why: names for why, names in found.items() if names}
