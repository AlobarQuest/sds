"""The readiness report's checklist: whether SDS serves an app of this kind, and for each feature
passed, failed, or couldn't check, with what to do about each thing that isn't passed.

The answers are onboarding's own readiness checks' (`readiness_checks`, `update_readiness`), run on
a clone in place of GitHub and on a footprint made of what was found. What nothing in a clone says
is added as couldn't check, so no feature passes for want of an answer: whether the checks hold a
production secret, which databases the app has, and an address that wasn't found. An address that
wasn't found is never asked for. An app's migrations need npm's files to be ones SDS serves, so what
keeps SDS from serving the app's kind keeps Migrations from passing too. A lock file SDS can't use
is one for the kind, Update, and Migrations alike.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Final, NoReturn

from sds.checks.result import Answer, Result
from sds.members_and_directives import readiness_checks, update_readiness
from sds.members_and_directives.footprint import Migrations
from sds.members_and_directives.found_in_app import AppFacts, InTheApp, Question, Value
from sds.members_and_directives.readiness import (
    ADDRESSES_ITEM,
    APP_ITEM,
    AddedBy,
    FeatureReadiness,
    Missing,
    ReadyFor,
    Unread,
    existing_item,
)
from sds.members_and_directives.readiness_checks import Readers, ReadsTheRepository, readiness_of
from sds.members_and_directives.readiness_found import Found
from sds.members_and_directives.update_readiness import PUSHED
from sds.modules.health.answers import HealthAnswer
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.member_entries import MemberName
from sds.record.member_parts import AppAt, HowOnboarded, Onboarded

# Stand-ins for what only a person can name. They're in no file a person is given.
STAND_IN: Final = "app"
STAND_IN_HOST: Final = "app.invalid"
STAND_IN_PATH: Final = "/"
STAND_IN_DATABASE: Final = "database"
STAND_IN_FOLDER: Final = "migrations"

# How the readiness checks name an app that's there already, by its stand-in name.
APP_EXISTS: Final = existing_item(f"the app {STAND_IN}")
WHOSE_APP: Final = f"whether the app {STAND_IN} is SDS's"
SAMPLES: Final = "docs/operations/onboarding-samples.md has one to copy"
RUN_AGAIN: Final = "Find out why, and run this again"
ONLY_GITHUB: Final = "only a branch pushed to GitHub shows it"
ONLY_A_PERSON: Final = "nothing in a clone says"
SECRETS_ASKED: Final = "whether the checks hold a production secret"
DATABASES_ASKED: Final = "which databases the app has"
WORKFLOWS_ASKED: Final = "the app's checks"
MIGRATIONS_ASKED: Final = "whether the app has a migration command"
FOLDER_ASKED: Final = "which folder holds the app's migrations"
COMMIT_PATH: Final = "where the app reports its running commit"
HEALTH_PATH: Final = "where the app answers its health check"
LOCK_AGAIN: Final = "Run npm install with a current npm, and commit the lock file"

TO_DO: Final = {
    readiness_checks.DOCKERFILE_ITEM: f"Add a Dockerfile. {SAMPLES}",
    readiness_checks.HEALTH_ITEM: (
        f"Have the app answer 200 there, with no redirect. If it doesn't have one, {SAMPLES}"
    ),
    readiness_checks.RUNNING_COMMIT: (
        f"See that the app is up, and replies there with the commit it was built from. {SAMPLES}"
    ),
    readiness_checks.HEALTH: "See that the app is up at its address, and run this again",
    readiness_checks.MIGRATIONS_ITEM: (
        "If the app has a database to migrate, add an npm script named migrate that runs its"
        " migrations. If it has none, nothing"
    ),
    readiness_checks.PROTECTION: (
        "On GitHub, open the repository's settings and look at the default branch's protection."
        " It has to require the app's checks, and no person's review. If it requires a pull"
        " request, it has to require branches to be up to date too. No ruleset may require a merge"
        " queue. sds-onboard reads all of this"
    ),
    update_readiness.NPM_ITEM: "SDS updates npm projects alone. Its other features don't need npm",
    update_readiness.MANIFEST_ITEM: "If the npm project is elsewhere, move it to the root",
    update_readiness.LOCK_FILE_ITEM: LOCK_AGAIN,
    update_readiness.NOT_LOCKED_ITEM: LOCK_AGAIN,
    APP_ITEM: "Nothing now: onboarding creates it",
    ADDRESSES_ITEM: "Nothing now: SDS's first deploy brings them",
    WHOSE_APP: (
        "Decide whether SDS creates the app anew, or the Warden takes over the one that's there"
    ),
    SECRETS_ASKED: (
        "Look at what each workflow that runs on a pushed branch uses, and answer the draft's"
        " question"
    ),
    DATABASES_ASKED: "Answer the draft's questions about databases",
    WORKFLOWS_ASKED: f"See that the app's checks run on every pushed branch. {SAMPLES}",
    FOLDER_ASKED: "Answer the draft's question about it",
    MIGRATIONS_ASKED: "Put npm's manifest right first",
    PUSHED: "Nothing now: sds-onboard finds out, by pushing a branch",
}

# The files that are there and couldn't be read as they are.
FILES: Final = frozenset(
    {
        readiness_checks.DOCKERFILE_ITEM,
        update_readiness.MANIFEST_ITEM,
        update_readiness.LOCK_FILE_ITEM,
    }
)
A_PLAIN_FILE: Final = "Have it be a plain file in the repository, not a link or a folder"
PUT_ITS_PATH: Final = f"Put its path in the draft, or add one. {SAMPLES}"


@dataclass(frozen=True)
class AppReads:
    """The reads of the app at its address: its running commit and its health at a host and path,
    and whether plain HTTP to a host is redirected to HTTPS."""

    running_commit: Callable[[str, str], RunningCommitAnswer]
    health: Callable[[str, str], HealthAnswer]
    https: Callable[[str], Result]


@dataclass(frozen=True)
class Checklist:
    """`kind` is whether SDS serves an app of this kind, and `why` each reason it doesn't, or that
    it couldn't be checked."""

    kind: Answer
    why: tuple[str, ...]
    features: tuple[FeatureReadiness, ...]


def checklist_of(
    clone: ReadsTheRepository,
    head: str,
    facts: AppFacts,
    host: str | None,
    reads: AppReads,
    now: datetime,
) -> Checklist:
    """The checklist of the app in `clone`, at `head`, deployed at `host` if it's deployed."""
    creates = frozenset({STAND_IN}) if host is None else frozenset()
    footprint = _footprint(facts, host, now)
    databases = frozenset(footprint.databases)
    # False asks nothing of the Warden's answer, which `_also_unread` adds as couldn't check.
    readers = _readers(clone, facts, reads)
    found = readiness_of(footprint, creates | databases, False, readers)
    npm = update_readiness.npms_kind(clone, head)
    kind, why = _kind(npm)
    features = tuple(_told_whole(each, facts, host, npm) for each in found.features)
    return Checklist(kind, why, features)


def _kind(found: list[Found]) -> tuple[Answer, tuple[str, ...]]:
    if missing := tuple(each.missing.what for each in found if each.missing is not None):
        return Answer.FAILED, missing
    unread = tuple(
        f"{each.unread.what}: {each.unread.reason}" for each in found if each.unread is not None
    )
    return (Answer.COULDNT_CHECK, unread) if unread else (Answer.PASSED, ())


def _footprint(facts: AppFacts, host: str | None, now: datetime) -> Onboarded:
    """Onboarding's entry of what was found, for the readiness checks alone: it's never stored."""
    command = facts.migration_command
    migrations = (
        Migrations(str(command.value), STAND_IN_FOLDER, (STAND_IN_DATABASE,))
        if isinstance(command, InTheApp)
        else None
    )
    at = host or STAND_IN_HOST
    return Onboarded(
        member=MemberName(client=STAND_IN, name=STAND_IN),
        by=Actor(ActorKind.WARDEN, STAND_IN),
        at=now,
        how=HowOnboarded.BY_THE_COMMAND,
        owner=STAND_IN,
        repository=STAND_IN,
        resource=STAND_IN,
        # Unless the clone holds no manifest, npm's files are read, and say why they can't be used.
        npm=not (isinstance(facts.npm, InTheApp) and facts.npm.value is False),
        databases=() if migrations is None else migrations.databases,
        deploys=AppAt(
            app=STAND_IN,
            running_commit_host=at,
            running_commit_path=_text(facts.running_commit_path) or STAND_IN_PATH,
            health_host=at,
            health_path=_text(facts.health_path) or STAND_IN_PATH,
        ),
        migrations=migrations,
    )


def _text(value: Value) -> str | None:
    return str(value.value) if isinstance(value, InTheApp) else None


def _readers(clone: ReadsTheRepository, facts: AppFacts, reads: AppReads) -> Readers:
    """The readiness checks' readers. An address that wasn't found isn't asked."""

    def running_commit(host: str, path: str) -> RunningCommitAnswer:
        if isinstance(facts.running_commit_path, Question):
            return RunningCommitAnswer(Report.COULDNT_CHECK, reason=_not_found(facts))
        return reads.running_commit(host, path)

    def health(host: str, path: str) -> HealthAnswer:
        if isinstance(facts.health_path, Question):
            return HealthAnswer(Answer.COULDNT_CHECK, reason=_not_found(facts))
        return reads.health(host, path)

    return Readers(clone, running_commit, health, reads.https, _never_pushes, _never_deployed)


def _not_found(facts: AppFacts) -> str:
    unread = "" if facts.whole else ", though some of them couldn't be read"
    return f"the app's files don't say its path, or give more than one{unread}"


def _never_pushes(*_: object) -> NoReturn:
    """Not reached: the checks push a branch only once the default branch's protection is read."""
    raise RuntimeError("the readiness report pushes nothing")


def _never_deployed(_: str) -> bool:
    return False


def _told_whole(
    found: FeatureReadiness, facts: AppFacts, host: str | None, npm: list[Found]
) -> FeatureReadiness:
    """`found`, with what a clone can't say. A feature that passed on what a clone says is couldn't
    check when it also needs that. Migrations also has what `npm`, the app's kind, lacks."""
    if found.feature is ReadyFor.BACKUPS:
        asked = Unread(DATABASES_ASKED, ONLY_A_PERSON)
        return FeatureReadiness(ReadyFor.BACKUPS, Answer.COULDNT_CHECK, unread=(asked,))
    if found.feature is ReadyFor.MIGRATIONS and isinstance(facts.migration_command, Question):
        asked = Unread(MIGRATIONS_ASKED, facts.migration_command.ask)
        return FeatureReadiness(ReadyFor.MIGRATIONS, Answer.COULDNT_CHECK, unread=(asked,))
    also = _also_unread(found.feature, facts, host)
    lacking: list[Missing] = []
    # An app with no migration command has no migrations for npm's files to keep from running.
    if found.feature is ReadyFor.MIGRATIONS and facts.migration_command is not None:
        lacking = [each.missing for each in npm if each.missing is not None]
        also += [each.unread for each in npm if each.unread is not None]
    if not also and not lacking:
        return found
    answer = Answer.COULDNT_CHECK if found.answer is Answer.PASSED else found.answer
    return replace(
        found,
        answer=Answer.FAILED if lacking else answer,
        missing=(*found.missing, *lacking),
        unread=(*found.unread, *also),
    )


def _also_unread(feature: ReadyFor, facts: AppFacts, host: str | None) -> list[Unread]:
    if feature is ReadyFor.UPDATE:
        also = [Unread(SECRETS_ASKED, ONLY_A_PERSON), Unread(PUSHED, ONLY_GITHUB)]
        if facts.workflows is None:
            also.append(Unread(WORKFLOWS_ASKED, "its workflows couldn't be read"))
        elif not facts.workflows:
            also.append(Unread(WORKFLOWS_ASKED, "the clone holds no workflow"))
        return also
    if feature is ReadyFor.MIGRATIONS:
        asked = isinstance(facts.migration_command, InTheApp) and isinstance(
            facts.migrations_path, Question
        )
        return [Unread(FOLDER_ASKED, "it isn't at a path SDS knows")] if asked else []
    if feature is not ReadyFor.DEPLOY or host is not None:
        return []
    paths = {COMMIT_PATH: facts.running_commit_path, HEALTH_PATH: facts.health_path}
    return [
        Unread(what, _not_found(facts))
        for what, path in paths.items()
        if isinstance(path, Question)
    ]


def checklist_text(checklist: Checklist, facts: AppFacts, questions: int) -> str:
    """The checklist as a page for a person, whether SDS serves the app's kind first."""
    lines = ["# What SDS needs from this app", "", *_kind_lines(checklist), ""]
    lines += [f"The draft footprint has {questions} questions for a person to answer.", ""]
    for each in checklist.features:
        lines += [
            f"## {each.feature.value}: {each.answer.value}",
            "",
            *_feature_lines(each, facts),
            "",
        ]
    if facts.env_files:
        files = _coded(facts.env_files)
        lines += ["## Settings files in the clone", ""]
        lines += [
            f"{files}: in a fresh clone, these are in the repository, and anyone who can read it"
            " can read what's in them. Change each secret they hold, and take the files out.",
            "",
        ]
    if facts.settings:
        lines += ["## Settings the app names", "", f"By name alone: {_coded(facts.settings)}.", ""]
    if not facts.whole:
        lines += ["Some of the app's files couldn't be read, so it may name other settings.", ""]
    return "\n".join(lines)


def _coded(names: tuple[str, ...]) -> str:
    return ", ".join(f"`{name}`" for name in names)


def _kind_lines(checklist: Checklist) -> list[str]:
    if checklist.kind is Answer.PASSED:
        return ["**SDS serves this kind of app:** an npm project with a lock file that SDS reads."]
    if checklist.kind is Answer.FAILED:
        said = "**SDS can't serve this app as it is.** Its updates and migrations need:"
        after = "Deploy and Backups don't need npm."
    else:
        said = "**Whether SDS can serve this kind of app couldn't be checked:**"
        after = f"{RUN_AGAIN}."
    return [said, "", *(f"- {why}" for why in checklist.why), "", after]


def _feature_lines(found: FeatureReadiness, facts: AppFacts) -> list[str]:
    if found.answer is Answer.PASSED:
        return ["Nothing to do."]
    missing = [_line("Missing", _said(each), _missing_to_do(each)) for each in found.missing]
    unread = [
        _line("Couldn't check", _unread(each), _unread_to_do(each, facts)) for each in found.unread
    ]
    return [*missing, *unread]


def _said(missing: Missing) -> str:
    return "the app, on the landlord's list" if missing.what == APP_EXISTS else missing.what


def _missing_to_do(missing: Missing) -> str:
    if missing.what == APP_EXISTS:
        return "Decide with the Warden, as below"
    if missing.added_by is AddedBy.ONBOARDING:
        return TO_DO.get(missing.what, "Nothing now: onboarding creates it")
    return TO_DO.get(missing.what, "Change this in the app, and run this again")


def _unread_to_do(unread: Unread, facts: AppFacts) -> str:
    if unread.reason == _not_found(facts):
        return PUT_ITS_PATH
    if unread.what in FILES:
        return A_PLAIN_FILE
    if unread.reason == readiness_checks.NOT_YET:
        return "Nothing now: it's read once the app is there"
    return TO_DO.get(unread.what, RUN_AGAIN)


def _unread(unread: Unread) -> str:
    what = "whether SDS runs the app that's there" if unread.what == WHOSE_APP else unread.what
    return f"{what}: {unread.reason}"


def _line(kind: str, what: str, to_do: str) -> str:
    return f"- {kind}: {what}. **What to do:** {to_do}."
