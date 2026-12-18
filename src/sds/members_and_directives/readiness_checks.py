"""Onboarding's readiness checks for one member, from its footprint (D-174), through the readers the
caller gives; this module reads nothing on its own and asks nothing of the landlord.

- Update: the footprint names npm; npm's lock file is at the default branch's head; and the default
  branch requires at least one check, which is how SDS knows the member's checks run in its CI.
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
landlord's reply to its create names it. An app or database the footprint names that onboarding
doesn't create already exists, and onboarding doesn't take it over: taking it over onto the
landlord's list is the Warden's decision (D-174), so it's missing, added outside SDS, and its check
is couldn't check, never passed. So Backups passes only for a member with no database, and Deploy
never passes at onboarding. Nothing here asks the landlord. Every other missing item is added
outside SDS.

What GitHub and the app return is checked by their modules before it gets here (rule 30); the
redirect's read gives a check's `Result`. GitHub's
couldn't check holds its HTTP status into `Unread`.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, Protocol

from sds.checks.result import Answer, Result
from sds.members_and_directives.readiness import (
    AddedBy,
    FeatureReadiness,
    Missing,
    Readiness,
    ReadyFor,
    Unread,
)
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_rule import Protection
from sds.modules.github.reader import LOCK_FILE
from sds.modules.health.answers import HealthAnswer
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.record.member_parts import AppAt, Onboarded

DOCKERFILE: Final = "Dockerfile"
NPM_ITEM: Final = "the footprint naming npm, the toolchain SDS reads"
LOCK_FILE_ITEM: Final = f"npm's lock file, {LOCK_FILE}, at the default branch"
CHECKS_ITEM: Final = "the member's checks in its CI, required by its default branch"
DOCKERFILE_ITEM: Final = f"a {DOCKERFILE} at the default branch"
APP_ITEM: Final = "the member's app"
HEALTH_ITEM: Final = "a health address that answers 200"
BEHIND_ITEM: Final = "the default branch's rule refusing a pull request that's behind it"
MIGRATIONS_ITEM: Final = "a migration command the npm toolchain module declares, in the footprint"
RUNNING_COMMIT: Final = "the app's running commit"
HEALTH: Final = "the app's health"
HTTPS: Final = "the app's HTTPS"
NOT_YET: Final = "it isn't there until onboarding creates it"
TAKING_IT_OVER: Final = "taking it over is the Warden's decision (D-174)"


class ReadsTheRepository(Protocol):
    """The GitHub reader's reads the checks take, for the member's repository."""

    def default_branch(self) -> GitHubAnswer[str]: ...
    def default_branch_head(self) -> GitHubAnswer[str]: ...
    def file_at(self, commit: str, path: str) -> GitHubAnswer[str]: ...
    def protection(self, branch: str) -> GitHubAnswer[Protection]: ...


@dataclass(frozen=True)
class Readers:
    """`running_commit` and `health` each read the app at the host and path they're given, and
    `https` whether plain HTTP to the host it's given is redirected to it over HTTPS."""

    repository: ReadsTheRepository
    running_commit: Callable[[str, str], RunningCommitAnswer]
    health: Callable[[str, str], HealthAnswer]
    https: Callable[[str], Result]


@dataclass(frozen=True)
class _Found:
    """One item's check: passed with neither, failed with what's missing alone, couldn't check
    with what's unread, and what's missing too where that's known."""

    missing: Missing | None = None
    unread: Unread | None = None


PASSED: Final = _Found()


def readiness_of(footprint: Onboarded, creates: frozenset[str], readers: Readers) -> Readiness:
    """Each feature's readiness for the member `footprint` is onboarding's entry for."""
    _check_creates(footprint, creates)
    repository = readers.repository
    head = repository.default_branch_head()
    protection = _protection(repository, repository.default_branch())
    features = [_feature(ReadyFor.UPDATE, _update(footprint, repository, head, protection))]
    if footprint.deploys is not None:
        deploy = _deploy(footprint.deploys, creates, readers, head, protection)
        features.append(_feature(ReadyFor.DEPLOY, deploy))
    backups = [_backup(name, creates) for name in footprint.databases]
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


def _update(
    footprint: Onboarded,
    repository: ReadsTheRepository,
    head: GitHubAnswer[str],
    protection: Protection | _Found,
) -> list[_Found]:
    lock = _file(repository, head, LOCK_FILE, LOCK_FILE_ITEM) if footprint.npm else _lacks(NPM_ITEM)
    if isinstance(protection, _Found):
        return [lock, protection]
    return [lock, PASSED if protection.required else _lacks(CHECKS_ITEM)]


def _deploy(
    at: AppAt,
    creates: frozenset[str],
    readers: Readers,
    head: GitHubAnswer[str],
    protection: Protection | _Found,
) -> list[_Found]:
    dockerfile = _file(readers.repository, head, DOCKERFILE, DOCKERFILE_ITEM)
    if at.app in creates:
        app = Missing(APP_ITEM, AddedBy.ONBOARDING)
        addresses = [
            _Found(app, Unread(RUNNING_COMMIT, NOT_YET)),
            _Found(app, Unread(HEALTH, NOT_YET)),
            _Found(app, Unread(HTTPS, NOT_YET)),
        ]
    else:
        hosts = dict.fromkeys((at.running_commit_host, at.health_host))
        addresses = [
            _running_commit(readers.running_commit(at.running_commit_host, at.running_commit_path)),
            _health(readers.health(at.health_host, at.health_path)),
            *(_https(host, readers.https(host)) for host in hosts),
            _already_there(f"the app {at.app}"),
        ]
    if isinstance(protection, _Found):
        return [dockerfile, *addresses, protection]
    loose = protection.rule.pull_request and not protection.rule.behind_refused
    return [dockerfile, *addresses, _lacks(BEHIND_ITEM) if loose else PASSED]


def _backup(name: str, creates: frozenset[str]) -> _Found:
    if name in creates:
        asked = f"whether the database {name} is on the landlord's list"
        return _Found(Missing(database_item(name), AddedBy.ONBOARDING), Unread(asked, NOT_YET))
    return _already_there(f"the database {name}")


def database_item(name: str) -> str:
    """What's missing for a database onboarding creates, by the landlord's name for it."""
    return f"the database {name}"


def _already_there(what: str) -> _Found:
    """An app or database that exists, which onboarding doesn't create or take over (D-174)."""
    return _Found(
        Missing(f"{what}, which exists: {TAKING_IT_OVER}", AddedBy.OUTSIDE_SDS),
        Unread(f"whether {what} is SDS's", TAKING_IT_OVER),
    )


def _migrations(footprint: Onboarded) -> _Found:
    if footprint.migrations is None:
        return _lacks(MIGRATIONS_ITEM)
    return PASSED if footprint.npm else _lacks(NPM_ITEM)


def _protection(repository: ReadsTheRepository, branch: GitHubAnswer[str]) -> Protection | _Found:
    """The default branch's protection, or why it couldn't be read."""
    if branch.answer is not Read.THE_ANSWER or branch.value is None:
        return _unread(branch)
    found = repository.protection(branch.value)
    if found.answer is not Read.THE_ANSWER or found.value is None:
        return _unread(found)
    return found.value


def _file(repository: ReadsTheRepository, head: GitHubAnswer[str], path: str, item: str) -> _Found:
    if head.answer is not Read.THE_ANSWER or head.value is None:
        return _unread(head)
    found = repository.file_at(head.value, path)
    if found.answer is Read.THE_ANSWER:
        return PASSED
    if found.answer is Read.NOT_THERE:
        return _lacks(item)
    return _unread(found)


def _running_commit(read: RunningCommitAnswer) -> _Found:
    if read.answer is Report.REPORTED:
        return PASSED
    return _Found(unread=Unread(RUNNING_COMMIT, read.reason))


def _health(read: HealthAnswer) -> _Found:
    if read.answer is Answer.PASSED:
        return PASSED
    if read.answer is Answer.FAILED:
        return _lacks(HEALTH_ITEM)
    return _Found(unread=Unread(HEALTH, read.reason))


def https_item(host: str) -> str:
    """What's missing for a public host that plain HTTP isn't redirected from to HTTPS."""
    return f"{host} served over HTTPS, with plain HTTP redirected to it"


def _https(host: str, read: Result) -> _Found:
    if read.answer is Answer.PASSED:
        return PASSED
    if read.answer is Answer.FAILED:
        return _lacks(https_item(host))
    return _Found(unread=Unread(f"{HTTPS} at {host}", read.reason))


def _unread(read: GitHubAnswer[object]) -> _Found:
    """A GitHub read that didn't give the answer, with its reason and status."""
    return _Found(unread=Unread(read.asked, read.reason or read.answer.value, read.status))


def _lacks(what: str) -> _Found:
    return _Found(missing=Missing(what, AddedBy.OUTSIDE_SDS))


def _feature(feature: ReadyFor, found: Sequence[_Found]) -> FeatureReadiness:
    """Failed when an item is missing that could be read; else couldn't check when one couldn't
    be read; else passed."""
    missing = tuple(dict.fromkeys(each.missing for each in found if each.missing is not None))
    unread = tuple(dict.fromkeys(each.unread for each in found if each.unread is not None))
    if any(each.missing is not None and each.unread is None for each in found):
        return FeatureReadiness(feature, Answer.FAILED, missing, unread)
    if unread:
        return FeatureReadiness(feature, Answer.COULDNT_CHECK, missing, unread)
    return FeatureReadiness(feature, Answer.PASSED)
