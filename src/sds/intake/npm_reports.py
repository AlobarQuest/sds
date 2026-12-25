"""What the npm reporter reports, and the texts of the reports that aren't Intake's own answers."""

from dataclasses import dataclass

from sds.intake.answers import IntakeAnswer, Refusal, Taken, couldnt_check, refused
from sds.modules.github.installed import LockedDependency
from sds.modules.toolchain import npm
from sds.record.member_entries import MemberName


@dataclass(frozen=True)
class NpmReport:
    """What one report came to: Intake's answer, for a member and a dependency where it's known.
    A dependency whose name isn't npm's isn't named. `among` names each dependency that a report on
    more than one is about."""

    member: MemberName | None
    dependency: str | None
    answer: IntakeAnswer
    among: frozenset[str] = frozenset()

    @property
    def unchecked(self) -> frozenset[str]:
        """The dependencies it says couldn't be checked: whether what was told of one before is
        still so isn't known."""
        if self.answer.taken is not Taken.COULDNT_CHECK:
            return frozenset()
        return self.among if self.dependency is None else self.among | {self.dependency}


@dataclass(frozen=True)
class KnownVulnerability:
    """A known vulnerability SDS doesn't fix, which the Warden is told of. `seriousness` is its
    advisories', in npm's words, or unknown. `no_fix_published` says that the member names the
    dependency itself, and npm holds no fixed version of it; otherwise SDS starts no work for it."""

    member: MemberName
    dependency: LockedDependency
    seriousness: str
    no_fix_published: bool = False


def cant_update(member: MemberName, name: str, what: str, why: npm.Refusal) -> NpmReport:
    detail = f"{what} isn't proposed, since {why.value}"
    return NpmReport(member, name, refused(Refusal.CANT_UPDATE, detail))


def is_a_cant_update(report: NpmReport | KnownVulnerability) -> bool:
    return isinstance(report, NpmReport) and report.answer.refusal is Refusal.CANT_UPDATE


def raised(member: MemberName | None, name: str | None, what: str, error: Exception) -> NpmReport:
    """Couldn't check, naming the error's type. Its text can hold a secret."""
    return NpmReport(member, name, couldnt_check(f"{what}: {type(error).__name__}"))
