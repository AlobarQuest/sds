"""Onboarding's readiness checks for one member, from its footprint (D-174), through the readers the
caller gives; this module reads nothing on its own and asks nothing of the landlord.

- Update: what `update_readiness` says, from the member's files, its default branch's rule, the
  Warden's answer about its checks' secrets, and the checks that ran on a branch SDS pushed.
- Deploy, only for an app that deploys: a Dockerfile at the default branch's head, one the landlord
  can build, since it builds each member's image with Docker's classic builder (`classic_builder`),
  a taken-over app's too; the app reports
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
addresses, once it reports a running commit. While it reports none, none of its other addresses is
read, and each is couldn't check: it isn't deployed yet (`NOT_DEPLOYED`), or, when the record says
Release deployed it, it's down (`DOWN`). When the addresses of an app that isn't deployed yet are
all that keep Deploy from passing, before the create or after it, Deploy lists `ADDRESSES_ITEM` too,
and is on once the client approves (`onboarding_proposal.features_on`): nothing answers there before
the first deploy, which only Deploy gives.

`taken_over` names what a takeover took, or would once the client approves. Such an app runs
already, so Deploy goes by its own checks, and it's read at its addresses. Such a database passes,
unless `proofs` gives the answer of its backup's test restore, for one that would be taken: it's
ready for Backups when that passed. When it failed, so does Backups. When it couldn't be checked,
Backups says why. Either way it's missing in the words an existing database is, which
`onboarding_proposal.databases_not_ready` finds it by, so it never keeps the others' backups off.

Any other app or database the footprint names exists, and onboarding doesn't take it over: taking it
over onto the landlord's list is the Warden's decision (D-174), so it's missing, added outside SDS,
and its check is couldn't check, never passed. Nothing here asks the landlord. Every other missing
item is added outside SDS.

What GitHub and the app return is checked by their modules before it gets here (rule 30); the
redirect's read gives a check's `Result`. GitHub's
couldn't check holds its HTTP status into `Unread`.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol

from sds.checks.classic_builder import classic_build
from sds.checks.result import Answer, Result
from sds.members_and_directives.readiness import (
    ADDRESSES_ITEM,
    APP_ITEM,
    TAKING_IT_OVER,
    AddedBy,
    FeatureReadiness,
    Missing,
    Readiness,
    ReadyFor,
    Unread,
    database_item,
    existing_item,
)
from sds.members_and_directives.readiness_found import HEAD, PASSED, Found, couldnt_read, lacks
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
# What's missing when the Dockerfile is there and the landlord can't build it, before why.
BUILDABLE_ITEM: Final = f"a {DOCKERFILE} that Docker's classic builder can build"
BEHIND_ITEM: Final = "the default branch's rule refusing a pull request that's behind it"
MIGRATIONS_ITEM: Final = "a migration command the npm toolchain module declares, in the footprint"
DEFAULT_BRANCH: Final = "the default branch"
PROTECTION: Final = "the default branch's protection"
RUNNING_COMMIT: Final = "the app's running commit"
HEALTH: Final = "the app's health"
HTTPS: Final = "the app's HTTPS"
NOT_YET: Final = "it isn't there until onboarding creates it"
NOT_DEPLOYED: Final = "the app onboarding created reports no running commit yet"
DOWN: Final = "the app was deployed, and reports no running commit now"
PROOF_UNCHECKED: Final = "whether its backup restores couldn't be checked"
NO_PROOFS: Final[Mapping[str, Answer]] = MappingProxyType({})


class ReadsTheRepository(ReadsNpmsFiles, Protocol):
    """The GitHub reader's reads the checks take, for the member's repository."""

    def default_branch(self) -> GitHubAnswer[str]: ...
    def default_branch_head(self) -> GitHubAnswer[str]: ...
    def text_at(self, commit: str, path: str) -> GitHubAnswer[str]: ...
    def protection(self, branch: str) -> GitHubAnswer[Protection]: ...


@dataclass(frozen=True)
class Readers:
    """`running_commit` and `health` each read the app at the host and path they're given, and
    `https` whether plain HTTP to the host it's given is redirected to it over HTTPS.
    `pushed_checks` pushes a branch at the commit it's given and gives whether the required checks
    it's given ran on it; it's asked at most once. `deployed` gives whether Release ever deployed
    the member's app, by the landlord's name, from the record of work."""

    repository: ReadsTheRepository
    running_commit: Callable[[str, str], RunningCommitAnswer]
    health: Callable[[str, str], HealthAnswer]
    https: Callable[[str], Result]
    pushed_checks: PushedChecks
    deployed: Callable[[str], bool]


def readiness_of(
    footprint: Onboarded,
    creates: frozenset[str],
    checks_hold_secrets: bool,
    readers: Readers,
    created: frozenset[str] = frozenset(),
    taken_over: frozenset[str] = frozenset(),
    proofs: Mapping[str, Answer] = NO_PROOFS,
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
        at, behind = footprint.deploys, _behind(protection)
        deploy = _deploy(at, creates, created, taken_over, readers, head, behind)
        features.append(_feature(ReadyFor.DEPLOY, deploy))
    owned = created | taken_over
    backups = [_backup(name, creates, owned, proofs) for name in footprint.databases]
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
    taken_over: frozenset[str],
    readers: Readers,
    head: GitHubAnswer[str],
    behind: Found,
) -> list[Found]:
    dockerfile = _dockerfile(readers.repository, head)
    if at.app in creates:
        app = Found(Missing(APP_ITEM, AddedBy.ONBOARDING), Unread(RUNNING_COMMIT, NOT_YET))
        return [dockerfile, app, *_not_deployed(NOT_YET, dockerfile, behind), behind]
    running = readers.running_commit(at.running_commit_host, at.running_commit_path)
    if at.app in created and running.answer is not Report.REPORTED:
        if readers.deployed(at.app):
            return [dockerfile, *_unread_addresses(DOWN, None), behind]
        return [dockerfile, *_not_deployed(NOT_DEPLOYED, dockerfile, behind), behind]
    hosts = dict.fromkeys((at.running_commit_host, at.health_host))
    return [
        dockerfile,
        _running_commit(running),
        _health(readers.health(at.health_host, at.health_path)),
        *(_https(host, readers.https(host)) for host in hosts),
        PASSED if at.app in created | taken_over else _already_there(f"the app {at.app}"),
        behind,
    ]


def _not_deployed(why: str, dockerfile: Found, behind: Found) -> list[Found]:
    """What Deploy finds at the addresses of an app that isn't deployed yet: nothing to read. They
    list `ADDRESSES_ITEM` only when what can be read now passed, so it's never listed beside another
    thing that keeps Deploy off."""
    only_these = dockerfile == behind == PASSED
    item = Missing(ADDRESSES_ITEM, AddedBy.ONBOARDING) if only_these else None
    return _unread_addresses(why, item)


def _unread_addresses(why: str, item: Missing | None) -> list[Found]:
    return [Found(item, Unread(what, why)) for what in (RUNNING_COMMIT, HEALTH, HTTPS)]


def _behind(protection: Protection | Found) -> Found:
    if isinstance(protection, Found):
        return protection
    loose = protection.rule.pull_request and not protection.rule.behind_refused
    return lacks(BEHIND_ITEM) if loose else PASSED


def _backup(
    name: str, creates: frozenset[str], owned: frozenset[str], proofs: Mapping[str, Answer]
) -> Found:
    if name in creates:
        asked = f"whether the database {name} is on the landlord's list"
        return Found(Missing(database_item(name), AddedBy.ONBOARDING), Unread(asked, NOT_YET))
    there = _already_there(database_item(name))
    match proofs.get(name):
        case None:
            return PASSED if name in owned else there
        case Answer.PASSED:
            return PASSED
        case Answer.FAILED:
            return Found(there.missing)
        case Answer.COULDNT_CHECK:
            asked = f"whether {database_item(name)} can be backed up"
            return Found(there.missing, Unread(asked, PROOF_UNCHECKED))


def _already_there(what: str) -> Found:
    """An app or database that exists, which onboarding doesn't create or take over (D-174)."""
    return Found(
        Missing(existing_item(what), AddedBy.OUTSIDE_SDS),
        Unread(f"whether {what} is SDS's", TAKING_IT_OVER),
    )


def _migrations(footprint: Onboarded) -> Found:
    if footprint.migrations is None:
        return lacks(MIGRATIONS_ITEM)
    return PASSED if footprint.npm else lacks(NPM_ITEM)


def _protection(repository: ReadsTheRepository, branch: GitHubAnswer[str]) -> Protection | Found:
    """The default branch's protection, or why it couldn't be read."""
    if branch.answer is not Read.THE_ANSWER or branch.value is None:
        return couldnt_read(DEFAULT_BRANCH, branch)
    found = repository.protection(branch.value)
    if found.answer is not Read.THE_ANSWER or found.value is None:
        return couldnt_read(PROTECTION, found)
    return found.value


def _dockerfile(repository: ReadsTheRepository, head: GitHubAnswer[str]) -> Found:
    if head.answer is not Read.THE_ANSWER or head.value is None:
        return couldnt_read(HEAD, head)
    found = repository.text_at(head.value, DOCKERFILE)
    if found.answer is Read.NOT_THERE:
        return lacks(DOCKERFILE_ITEM)
    if found.answer is not Read.THE_ANSWER or found.value is None:
        return couldnt_read(DOCKERFILE_ITEM, found)
    judged = classic_build(found.value)
    if judged.answer is Answer.PASSED:
        return PASSED
    if judged.answer is Answer.FAILED:
        return lacks(f"{BUILDABLE_ITEM}: {judged.reason}")
    return Found(unread=Unread(DOCKERFILE_ITEM, judged.reason))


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
