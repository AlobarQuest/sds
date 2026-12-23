"""Onboarding's readiness checks for one member, from its footprint (D-174), through the readers the
caller gives; this module reads nothing on its own and asks nothing of the landlord.

- Update: what `update_readiness` says, from the member's files, its default branch's rule, the
  Warden's answer about its checks' secrets, and the checks that ran on a branch SDS pushed.
- Deploy, only for an app that deploys: a Dockerfile at the default branch's head; the app reports
  its running commit, as a valid commit (D-142), and answers its health check with 200 (D-154);
  each public host it's read at, its running commit's and its health's, each once, redirects plain
  HTTP to itself over HTTPS (the Warden, 2026-12-18); and, where the default branch requires a pull
  request, its rule refuses one that's behind it. The footprint keeps each host as a bare DNS name,
  so a host given as `http://` is refused before it's kept.
- Backups: the landlord's list holds each of the member's databases (D-171). A member with none has
  nothing to back up, so passes.
- Migrations, only for an app that deploys: the footprint names npm and picks a migration command;
  the footprint's own check has refused any pick the npm toolchain module doesn't declare (D-172).

`creates` names, by the landlord's names, the app and databases onboarding will create. An app it
creates has nothing at its addresses yet, so their checks are couldn't check, never passed, and the
app is missing, onboarding creating it; a database it creates is missing the same way, until the
landlord's reply to its create names it. `created` names those onboarding created for the member
before, so they're on the landlord's list: such a database passes, and such an app is read at its
addresses. Any other app or database the footprint names that onboarding doesn't create exists, and
onboarding doesn't take it over: taking it over onto the landlord's list is the Warden's decision
(D-174), so it's missing, added outside SDS, and its check is couldn't check, never passed. So at a
member's first onboarding Backups passes only with no database, and Deploy never does. Nothing here
asks the landlord. Every other missing item is added outside SDS.

What GitHub and the app return is checked by their modules before it gets here (rule 30); the
redirect's read gives a check's `Result`. GitHub's
couldn't check holds its HTTP status into `Unread`.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, Protocol

from sds.checks.result import Answer, Result
from sds.members_and_directives.readiness import (
    APP_ITEM,
    AddedBy,
    FeatureReadiness,
    Missing,
    Readiness,
    ReadyFor,
    Unread,
    database_item,
)
from sds.members_and_directives.readiness_found import PASSED, Found, couldnt_read, lacks
from sds.members_and_directives.update_readiness import (
    NPM_ITEM,
    PushedChecks,
    ReadsNpmsFiles,
    update_readiness,
)
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_rule import Protection
from sds.modules.health.answers import HealthAnswer
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.record.member_parts import AppAt, Onboarded

DOCKERFILE: Final = "Dockerfile"
DOCKERFILE_ITEM: Final = f"a {DOCKERFILE} at the default branch"
HEALTH_ITEM: Final = "a health address that answers 200"
BEHIND_ITEM: Final = "the default branch's rule refusing a pull request that's behind it"
MIGRATIONS_ITEM: Final = "a migration command the npm toolchain module declares, in the footprint"
RUNNING_COMMIT: Final = "the app's running commit"
HEALTH: Final = "the app's health"
HTTPS: Final = "the app's HTTPS"
NOT_YET: Final = "it isn't there until onboarding creates it"
TAKING_IT_OVER: Final = "taking it over is the Warden's decision (D-174)"


class ReadsTheRepository(ReadsNpmsFiles, Protocol):
    """The GitHub reader's reads the checks take, for the member's repository."""

    def default_branch(self) -> GitHubAnswer[str]: ...
    def default_branch_head(self) -> GitHubAnswer[str]: ...
    def file_at(self, commit: str, path: str) -> GitHubAnswer[str]: ...
    def protection(self, branch: str) -> GitHubAnswer[Protection]: ...


@dataclass(frozen=True)
class Readers:
    """`running_commit` and `health` each read the app at the host and path they're given, and
    `https` whether plain HTTP to the host it's given is redirected to it over HTTPS.
    `pushed_checks` pushes a branch at the commit it's given and gives whether the required checks
    it's given ran on it; it's asked at most once."""

    repository: ReadsTheRepository
    running_commit: Callable[[str, str], RunningCommitAnswer]
    health: Callable[[str, str], HealthAnswer]
    https: Callable[[str], Result]
    pushed_checks: PushedChecks


def readiness_of(
    footprint: Onboarded,
    creates: frozenset[str],
    checks_hold_secrets: bool,
    readers: Readers,
    created: frozenset[str] = frozenset(),
) -> Readiness:
    """Each feature's readiness for the member `footprint` is onboarding's entry for.
    `checks_hold_secrets` is the Warden's answer in the onboarding file."""
    _check_creates(footprint, creates)
    repository = readers.repository
    head = repository.default_branch_head()
    protection = _protection(repository, repository.default_branch())
    update = update_readiness(
        footprint.npm, checks_hold_secrets, repository, readers.pushed_checks, head, protection
    )
    features = [_feature(ReadyFor.UPDATE, update)]
    if footprint.deploys is not None:
        deploy = _deploy(footprint.deploys, creates, created, readers, head, protection)
        features.append(_feature(ReadyFor.DEPLOY, deploy))
    backups = [_backup(name, creates, created) for name in footprint.databases]
    features.append(_feature(ReadyFor.BACKUPS, backups))
    if footprint.deploys is not None:
        features.append(_feature(ReadyFor.MIGRATIONS, [_migrations(footprint)]))
    return Readiness(tuple(features))


def _check_creates(footprint: Onboarded, creates: frozenset[str]) -> None:
    if type(footprint) is not Onboarded:
        raise ValueError("readiness is checked for onboarding's entry")
    if type(creates) is not frozenset or not all(type(name) is str for name in creates):
        raise ValueError("what onboarding creates is a frozenset of the landlord's names")
    app = set() if footprint.deploys is None else {footprint.deploys.app}
    if not creates <= app | set(footprint.databases):
        raise ValueError("onboarding creates only the footprint's app and databases")


def _deploy(
    at: AppAt,
    creates: frozenset[str],
    created: frozenset[str],
    readers: Readers,
    head: GitHubAnswer[str],
    protection: Protection | Found,
) -> list[Found]:
    dockerfile = _file(readers.repository, head, DOCKERFILE, DOCKERFILE_ITEM)
    if at.app in creates:
        app = Missing(APP_ITEM, AddedBy.ONBOARDING)
        addresses = [
            Found(app, Unread(RUNNING_COMMIT, NOT_YET)),
            Found(app, Unread(HEALTH, NOT_YET)),
            Found(app, Unread(HTTPS, NOT_YET)),
        ]
    else:
        hosts = dict.fromkeys((at.running_commit_host, at.health_host))
        addresses = [
            _running_commit(readers.running_commit(at.running_commit_host, at.running_commit_path)),
            _health(readers.health(at.health_host, at.health_path)),
            *(_https(host, readers.https(host)) for host in hosts),
            PASSED if at.app in created else _already_there(f"the app {at.app}"),
        ]
    if isinstance(protection, Found):
        return [dockerfile, *addresses, protection]
    loose = protection.rule.pull_request and not protection.rule.behind_refused
    return [dockerfile, *addresses, lacks(BEHIND_ITEM) if loose else PASSED]


def _backup(name: str, creates: frozenset[str], created: frozenset[str]) -> Found:
    if name in creates:
        asked = f"whether the database {name} is on the landlord's list"
        return Found(Missing(database_item(name), AddedBy.ONBOARDING), Unread(asked, NOT_YET))
    return PASSED if name in created else _already_there(f"the database {name}")


def _already_there(what: str) -> Found:
    """An app or database that exists, which onboarding doesn't create or take over (D-174)."""
    return Found(
        Missing(f"{what}, which exists: {TAKING_IT_OVER}", AddedBy.OUTSIDE_SDS),
        Unread(f"whether {what} is SDS's", TAKING_IT_OVER),
    )


def _migrations(footprint: Onboarded) -> Found:
    if footprint.migrations is None:
        return lacks(MIGRATIONS_ITEM)
    return PASSED if footprint.npm else lacks(NPM_ITEM)


def _protection(repository: ReadsTheRepository, branch: GitHubAnswer[str]) -> Protection | Found:
    """The default branch's protection, or why it couldn't be read."""
    if branch.answer is not Read.THE_ANSWER or branch.value is None:
        return couldnt_read(branch)
    found = repository.protection(branch.value)
    if found.answer is not Read.THE_ANSWER or found.value is None:
        return couldnt_read(found)
    return found.value


def _file(repository: ReadsTheRepository, head: GitHubAnswer[str], path: str, item: str) -> Found:
    if head.answer is not Read.THE_ANSWER or head.value is None:
        return couldnt_read(head)
    found = repository.file_at(head.value, path)
    if found.answer is Read.THE_ANSWER:
        return PASSED
    if found.answer is Read.NOT_THERE:
        return lacks(item)
    return couldnt_read(found)


def _running_commit(read: RunningCommitAnswer) -> Found:
    if read.answer is Report.REPORTED:
        return PASSED
    return Found(unread=Unread(RUNNING_COMMIT, read.reason))


def _health(read: HealthAnswer) -> Found:
    if read.answer is Answer.PASSED:
        return PASSED
    if read.answer is Answer.FAILED:
        return lacks(HEALTH_ITEM)
    return Found(unread=Unread(HEALTH, read.reason))


def https_item(host: str) -> str:
    """What's missing for a public host that plain HTTP isn't redirected from to HTTPS."""
    return f"{host} served over HTTPS, with plain HTTP redirected to it"


def _https(host: str, read: Result) -> Found:
    if read.answer is Answer.PASSED:
        return PASSED
    if read.answer is Answer.FAILED:
        return lacks(https_item(host))
    return Found(unread=Unread(f"{HTTPS} at {host}", read.reason))


def _feature(feature: ReadyFor, found: Sequence[Found]) -> FeatureReadiness:
    """Failed when an item is missing that could be read; else couldn't check when one couldn't
    be read; else passed."""
    missing = tuple(dict.fromkeys(each.missing for each in found if each.missing is not None))
    unread = tuple(dict.fromkeys(each.unread for each in found if each.unread is not None))
    if any(each.missing is not None and each.unread is None for each in found):
        return FeatureReadiness(feature, Answer.FAILED, missing, unread)
    if unread:
        return FeatureReadiness(feature, Answer.COULDNT_CHECK, missing, unread)
    return FeatureReadiness(feature, Answer.PASSED)
