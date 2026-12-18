"""Onboarding's entry, from the TOML file a person writes for one member until B7's onboarding asks
exist (rule 30: what a person types is checked before it's used).

The file names the member and its footprint, and nothing else:

    member = "app-a"
    owner = "example-owner"              # the member's GitHub repository: its owner,
    repository = "example-app"           # its name,
    resource = "repository-resource-1"   # and the landlord's name for it
    npm = true                           # whether the footprint names npm
    commands = ["test", "build"]         # optional: the npm commands a model may run, in order
    databases = ["database-resource-1"]  # optional: the landlord's names for its databases

    [deploys]                            # only for an app that deploys from its default branch
    app = "app-resource-1"
    running_commit_host = "app.example.test"
    running_commit_path = "/commit"
    health_host = "app.example.test"
    health_path = "/health"

    [migrations]                         # only for an app that deploys and has migrations to run
    command = "migrate"                  # the npm migration command it picks
    path = "db/migrations"               # the folder in the member that holds them
    databases = ["database-resource-1"]  # the databases they run on, among its own

A key missing, a key of another name, or a value of another type is refused, and so is a footprint
that fails its checks. `OnboardingFileError` names what's wrong and never repeats a value.
"""

import tomllib
from dataclasses import fields
from datetime import datetime
from typing import Final

from sds.members_and_directives.footprint import Migrations
from sds.orchestrator.actors import Actor
from sds.record.member_entries import MemberName
from sds.record.member_parts import AppAt, HowOnboarded, Onboarded

TEXTS: Final = ("member", "owner", "repository", "resource")
NPM: Final = "npm"
COMMANDS: Final = "commands"
DATABASES: Final = "databases"
DEPLOYS: Final = "deploys"
MIGRATIONS: Final = "migrations"
MIGRATIONS_KEYS: Final = frozenset({"command", "path", "databases"})
APP_AT: Final = tuple(each.name for each in fields(AppAt))


class OnboardingFileError(ValueError):
    """The file isn't onboarding's entry. The message names what's wrong, never a value."""


def onboarding_from(text: str, client: str, by: Actor, at: datetime) -> Onboarded:
    """Onboarding's entry, done by hand by `by`, for `client`'s member the file names."""
    try:
        given = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        # Not swallowed: refused in fixed words, since the parse's message can repeat the text.
        raise OnboardingFileError("the file isn't TOML") from None
    _exactly(
        given, {*TEXTS, NPM, COMMANDS, DATABASES, DEPLOYS, MIGRATIONS}, {*TEXTS, NPM}, "the file"
    )
    texts = {key: _text(given[key], key) for key in TEXTS}
    if type(given[NPM]) is not bool:
        raise OnboardingFileError(f"the file's {NPM} isn't true or false")
    commands = _names(given.get(COMMANDS, []), COMMANDS)
    databases = _names(given.get(DATABASES, []), DATABASES)
    deploys = _deploys(given.get(DEPLOYS))
    migrations = _migrations(given.get(MIGRATIONS))
    try:
        return Onboarded(
            member=MemberName(client=client, name=texts["member"]),
            by=by,
            at=at,
            how=HowOnboarded.BY_HAND,
            owner=texts["owner"],
            repository=texts["repository"],
            resource=texts["resource"],
            npm=given[NPM],
            commands=commands,
            databases=databases,
            deploys=deploys,
            migrations=None if migrations is None else Migrations(*migrations),
        )
    except ValueError as error:
        # Not swallowed: refused with the footprint's own words, which name the fact and never
        # repeat its value.
        raise OnboardingFileError(f"the footprint is refused: {error}") from None


def _exactly(given: dict[str, object], allowed: set[str], required: set[str], what: str) -> None:
    if not set(given) <= allowed:
        raise OnboardingFileError(f"{what} holds a key onboarding's entry doesn't have")
    if missing := sorted(required - set(given)):
        raise OnboardingFileError(f"{what} has no {', '.join(missing)}")


def _text(value: object, key: str) -> str:
    if type(value) is not str:
        raise OnboardingFileError(f"the file's {key} isn't text")
    return value


def _names(value: object, key: str) -> tuple[str, ...]:
    if type(value) is not list or not all(type(each) is str for each in value):
        raise OnboardingFileError(f"the file's {key} aren't a list of names")
    return tuple(value)


def _deploys(value: object) -> AppAt | None:
    if value is None:
        return None
    if type(value) is not dict:
        raise OnboardingFileError(f"the file's {DEPLOYS} isn't a table")
    _exactly(value, set(APP_AT), set(APP_AT), f"the file's {DEPLOYS}")
    return AppAt(**{key: _text(value[key], f"{DEPLOYS}.{key}") for key in APP_AT})


def _migrations(value: object) -> tuple[str, str, tuple[str, ...]] | None:
    """The migrations table's command, path, and databases, which `Migrations` takes in order."""
    if value is None:
        return None
    if type(value) is not dict:
        raise OnboardingFileError(f"the file's {MIGRATIONS} isn't a table")
    _exactly(value, set(MIGRATIONS_KEYS), set(MIGRATIONS_KEYS), f"the file's {MIGRATIONS}")
    return (
        _text(value["command"], f"{MIGRATIONS}.command"),
        _text(value["path"], f"{MIGRATIONS}.path"),
        _names(value["databases"], f"{MIGRATIONS}.databases"),
    )
