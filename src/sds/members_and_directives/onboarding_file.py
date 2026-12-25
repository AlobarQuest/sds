"""Onboarding's entry, and what onboarding asks the landlord to create, from the TOML file the
Warden writes for one member and gives the onboarding command (rule 30: what a person types is
checked before it's used).

The file names the member, its footprint, and what onboarding creates, and nothing else:

    member = "app-a"
    owner = "example-owner"              # the member's GitHub repository: its owner,
    repository = "example-app"           # its name,
    resource = "repository-resource-1"   # and the landlord's name for it
    npm = true                           # whether the footprint names npm
    checks_hold_production_secrets = false  # whether any workflow that runs on a pushed branch does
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

    [creates]                            # what onboarding asks the landlord for
    instance_network = "instance-net"    # the client's instance network, for Change Manager
    apps_network = "apps-net"            # the client's apps network, for the app and databases
    change_manager = { port = 8000, cpu_millicores = 500, memory_mib = 256 }
    app = { branch = "main", port = 3000, cpu_millicores = 500, memory_mib = 256 }
    databases = { database-resource-1 = { cpu_millicores = 250, memory_mib = 256 } }

    [takes_over]                         # only to take over an app that already runs
    app = "app-uuid-1"                   # the hosting's id of the app `[deploys]` names
    databases = { database-resource-1 = "database-uuid-1" }  # and of each of its databases

In `[takes_over]`, `databases` gives every database the footprint names, each its own id, and is
left out for an app with none. Such a file creates no app or database. The landlord's kept list is
given with it, and has to hold the same ids (`take_over_file`).

In `[creates]`, `app` is only for an app onboarding creates, by the name `[deploys]` gives it, from
the repository `resource` names; `databases` names, among the footprint's, those it creates. Each is
optional: an app or database the footprint names that onboarding doesn't create already exists. One
that onboarding created for the member before is left as it is, whatever the file says of it. The
client's Change Manager is asked for at the member's first onboarding, by the name the instance's
settings give it, served at the host they give it. The app is served at each host `[deploys]` reads
it at, each once.

`checks_hold_production_secrets` is the Warden's answer, and has no default: SDS's branches run the
member's checks before a person has seen the change, and SDS can't tell a production secret from a
test one. A test-only secret, and one that only a deploy from the default branch uses, are a no.

A key missing, a key of another name, or a value of another type is refused, and so is a host longer
than DNS takes (`host_length`), and a footprint that fails its checks. `OnboardingFileError` names
what's wrong and never repeats a value.
"""

import tomllib
from dataclasses import dataclass, fields, replace
from datetime import datetime
from typing import Final, cast

from sds.identity_and_secrets.landlord_create_app import AppAsk
from sds.identity_and_secrets.landlord_create_change_manager import ChangeManagerAsk
from sds.identity_and_secrets.landlord_create_database import DatabaseAsk
from sds.members_and_directives.footprint import Migrations
from sds.members_and_directives.host_length import TOO_LONG, is_too_long
from sds.members_and_directives.onboarding_proposal import (
    AppToCreate,
    DatabaseToCreate,
    ToCreate,
)
from sds.orchestrator.actors import Actor
from sds.record.member_entries import MemberName
from sds.record.member_parts import AppAt, HowOnboarded, Onboarded

TEXTS: Final = ("member", "owner", "repository", "resource")
NPM: Final = "npm"
CHECKS_HOLD_SECRETS: Final = "checks_hold_production_secrets"
COMMANDS: Final = "commands"
DATABASES: Final = "databases"
DEPLOYS: Final = "deploys"
MIGRATIONS: Final = "migrations"
MIGRATIONS_KEYS: Final = frozenset({"command", "path", "databases"})
APP_AT: Final = tuple(each.name for each in fields(AppAt))
CREATES: Final = "creates"
TAKES_OVER: Final = "takes_over"
NETWORKS: Final = ("instance_network", "apps_network")
CHANGE_MANAGER: Final = "change_manager"
APP: Final = "app"
LIMITS: Final = ("cpu_millicores", "memory_mib")
SERVES: Final = ("port", *LIMITS)


class OnboardingFileError(ValueError):
    """The file isn't onboarding's entry. The message names what's wrong, never a value."""


@dataclass(frozen=True)
class Creates:
    """The landlord's asks onboarding makes: the client's Change Manager, and the member's app and
    databases it creates, if any, the databases in the footprint's order."""

    change_manager: ChangeManagerAsk
    app: AppAsk | None
    databases: tuple[DatabaseAsk, ...]

    @property
    def names(self) -> frozenset[str]:
        """The landlord's names of the member's app and databases onboarding creates."""
        app = () if self.app is None else (self.app.resource,)
        return frozenset({*app, *(each.resource for each in self.databases)})

    @property
    def to_create(self) -> ToCreate:
        """What these asks create for the member, as the client approves it."""
        app = self.app
        return ToCreate(
            app=None
            if app is None
            else AppToCreate(
                branch=app.branch,
                port=app.port,
                cpu_millicores=app.cpu_millicores,
                memory_mib=app.memory_mib,
            ),
            databases=tuple(
                DatabaseToCreate(
                    name=each.resource,
                    cpu_millicores=each.cpu_millicores,
                    memory_mib=each.memory_mib,
                )
                for each in self.databases
            ),
        )

    def without(self, created: frozenset[str]) -> "Creates":
        """These asks, less the app and databases `created` names, which are there already."""
        app = None if self.app is None or self.app.resource in created else self.app
        databases = tuple(each for each in self.databases if each.resource not in created)
        return replace(self, app=app, databases=databases)


@dataclass(frozen=True)
class TakesOver:
    """The hosting's ids of the app the footprint names, and of its databases, in the footprint's
    order."""

    app: str
    databases: tuple[str, ...]


def onboarding_from(text: str, client: str, by: Actor, at: datetime) -> Onboarded:
    """Onboarding's entry, by the command run by `by`, for `client`'s member the file names. It
    names no feature on: the command names them once the landlord has created what it asks."""
    try:
        given = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        # Not swallowed: refused in fixed words, since the parse's message can repeat the text.
        raise OnboardingFileError("the file isn't TOML") from None
    required = {*TEXTS, NPM, CHECKS_HOLD_SECRETS}
    optional = {COMMANDS, DATABASES, DEPLOYS, MIGRATIONS, CREATES, TAKES_OVER}
    _exactly(given, required | optional, required, "the file")
    texts = {key: _text(given[key], key) for key in TEXTS}
    npm = _flag(given[NPM], NPM)
    _flag(given[CHECKS_HOLD_SECRETS], CHECKS_HOLD_SECRETS)
    commands = _names(given.get(COMMANDS, []), COMMANDS)
    databases = _names(given.get(DATABASES, []), DATABASES)
    deploys = _deploys(given.get(DEPLOYS))
    migrations = _migrations(given.get(MIGRATIONS))
    try:
        return Onboarded(
            member=MemberName(client=client, name=texts["member"]),
            by=by,
            at=at,
            how=HowOnboarded.BY_THE_COMMAND,
            owner=texts["owner"],
            repository=texts["repository"],
            resource=texts["resource"],
            npm=npm,
            commands=commands,
            databases=databases,
            deploys=deploys,
            migrations=None if migrations is None else Migrations(*migrations),
        )
    except ValueError as error:
        # Not swallowed: refused with the footprint's own words, which name the fact and never
        # repeat its value.
        raise OnboardingFileError(f"the footprint is refused: {error}") from None


def checks_hold_secrets_from(text: str) -> bool:
    """The Warden's answer, in the file whose text `onboarding_from` took: whether any workflow
    that runs on a pushed branch holds a production secret."""
    return _flag(tomllib.loads(text).get(CHECKS_HOLD_SECRETS), CHECKS_HOLD_SECRETS)


def takes_over_from(text: str, footprint: Onboarded, creates: Creates) -> TakesOver | None:
    """The ids the file's `[takes_over]` gives for `footprint`'s app and databases, or None when it
    has none. `footprint` and `creates` are what the same text gives."""
    given = tomllib.loads(text)
    if TAKES_OVER not in given:
        return None
    what = f"the file's {TAKES_OVER}"
    table = _table(given[TAKES_OVER], what)
    _exactly(table, {APP, DATABASES}, {APP}, what)
    if footprint.deploys is None:
        raise OnboardingFileError(f"{what} has an app, but the footprint names none")
    if creates.names:
        raise OnboardingFileError(f"{what} takes over an app, so {CREATES} can't create anything")
    ids = _table(table.get(DATABASES, {}), f"{what}.{DATABASES}")
    if set(ids) != set(footprint.databases):
        raise OnboardingFileError(f"{what} doesn't name just the footprint's databases")
    app = _text(table[APP], f"{TAKES_OVER}.{APP}")
    databases = tuple(_text(ids[name], f"{TAKES_OVER}.{DATABASES}") for name in footprint.databases)
    if len({app, *databases}) != 1 + len(databases):
        raise OnboardingFileError(f"{what} gives an id twice")
    return TakesOver(app, databases)


def _exactly(given: dict[str, object], allowed: set[str], required: set[str], what: str) -> None:
    if not set(given) <= allowed:
        raise OnboardingFileError(f"{what} holds a key onboarding's entry doesn't have")
    if missing := sorted(required - set(given)):
        raise OnboardingFileError(f"{what} has no {', '.join(missing)}")


def _flag(value: object, key: str) -> bool:
    if type(value) is not bool:
        raise OnboardingFileError(f"the file's {key} isn't true or false")
    return value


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
    at = AppAt(**{key: _text(value[key], f"{DEPLOYS}.{key}") for key in APP_AT})
    hosts = {"running_commit_host": at.running_commit_host, "health_host": at.health_host}
    for key, host in hosts.items():
        if is_too_long(host):
            raise OnboardingFileError(f"the file's {DEPLOYS}.{key} is {TOO_LONG}")
    return at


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


def creates_from(
    text: str, footprint: Onboarded, change_manager: str, change_manager_host: str
) -> Creates:
    """The asks the file's `[creates]` gives for `footprint`, the entry `onboarding_from` gives
    for the same text; `change_manager` is the landlord's name for the client's Change Manager,
    and `change_manager_host` the host it's served at."""
    given = tomllib.loads(text)
    if CREATES not in given:
        raise OnboardingFileError(f"the file has no {CREATES}")
    table = _table(given[CREATES], f"the file's {CREATES}")
    allowed, required = {*NETWORKS, CHANGE_MANAGER, APP, DATABASES}, {*NETWORKS, CHANGE_MANAGER}
    _exactly(table, allowed, required, f"the file's {CREATES}")
    instance_network, apps_network = (_text(table[key], f"{CREATES}.{key}") for key in NETWORKS)
    try:
        return Creates(
            change_manager=ChangeManagerAsk(
                change_manager,
                instance_network,
                *_whole(table[CHANGE_MANAGER], SERVES),
                domains=(change_manager_host,),
            ),
            app=_app(table.get(APP), footprint, apps_network),
            databases=_databases(table.get(DATABASES, {}), footprint, apps_network),
        )
    except ValueError as error:
        if type(error) is OnboardingFileError:
            raise
        # Not swallowed: refused with the ask's own words, which never repeat a value.
        raise OnboardingFileError(f"the file's {CREATES} is refused: {error}") from None


def _app(value: object, footprint: Onboarded, network: str) -> AppAsk | None:
    if value is None:
        return None
    if footprint.deploys is None:
        raise OnboardingFileError(f"the file's {CREATES} has an app, but it doesn't deploy")
    table = _table(value, f"the file's {CREATES}.{APP}")
    port, cpu, memory = _whole(table, SERVES, frozenset({"branch"}))
    branch = _text(table["branch"], f"{CREATES}.{APP}.branch")
    at = footprint.deploys
    domains = tuple(dict.fromkeys((at.running_commit_host, at.health_host)))
    return AppAsk(at.app, footprint.resource, branch, network, port, cpu, memory, domains)


def _databases(value: object, footprint: Onboarded, network: str) -> tuple[DatabaseAsk, ...]:
    table = _table(value, f"the file's {CREATES}.{DATABASES}")
    if not set(table) <= set(footprint.databases):
        raise OnboardingFileError(f"the file's {CREATES} has a database the footprint doesn't")
    return tuple(
        DatabaseAsk(name, network, *_whole(table[name], LIMITS))
        for name in footprint.databases
        if name in table
    )


def _whole(
    value: object, keys: tuple[str, ...], more: frozenset[str] = frozenset()
) -> tuple[int, ...]:
    """The table's whole numbers under `keys`, in their order, beside the keys `more` names;
    their bounds are the ask's."""
    table = _table(value, f"the file's {CREATES}")
    _exactly(table, {*keys, *more}, {*keys, *more}, f"a table in the file's {CREATES}")
    if not all(type(table[key]) is int for key in keys):
        raise OnboardingFileError(f"a table in the file's {CREATES} holds a number not whole")
    return tuple(cast(int, table[key]) for key in keys)


def _table(value: object, what: str) -> dict[str, object]:
    if type(value) is not dict:
        raise OnboardingFileError(f"{what} isn't a table")
    return cast(dict[str, object], value)
