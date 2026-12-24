"""What an app's own files say of the values onboarding needs, for the draft footprint. Each value
says where it was found, and one that wasn't found is a question for a person, never a guess.

Everything here comes from files outside SDS (rule 30), any of which can hold a secret (rule 23). So
only what fits a fixed shape is kept: a port, an address's path that ends in a known name, one of
the npm module's own commands, and the names of settings, secrets, and files. A name of another
shape, or that has a secret's shape, is never repeated, and neither is any other text.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final, Protocol

from sds.checks.json_object import object_from
from sds.checks.secret_shapes import kinds_in
from sds.checks.workflows import WORKFLOWS
from sds.identity_and_secrets.landlord_create_reply import LARGEST_PORT
from sds.members_and_directives.readiness_checks import DOCKERFILE
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.reader import MANIFEST
from sds.modules.toolchain.npm import SECTIONS
from sds.modules.toolchain.npm_commands import DECLARED, MIGRATIONS

SHOWN: Final = re.compile(r"[\w./@+()\[\]-]{1,200}", re.ASCII)
NOT_SHOWN: Final = "a file whose name isn't shown"
SOME_UNREAD: Final = "some of the app's files couldn't be read"

HEALTH_NAMES: Final = ("health", "healthz", "healthcheck", "health-check")
COMMIT_NAMES: Final = ("running-commit", "commit")
MIGRATION_FOLDERS: Final = (
    "migrations",
    "db/migrations",
    "database/migrations",
    "src/migrations",
    "prisma/migrations",
)
# What a Node app that uses a database most often names among its dependencies.
DATABASE_CLIENTS: Final = frozenset(
    "@prisma/client drizzle-orm knex mongodb mongoose mysql mysql2 pg postgres prisma sequelize"
    " typeorm".split()
)
DATABASE_SETTING: Final = re.compile(
    r"(?:.*_)?(?:DATABASE|DB|POSTGRES|PG|MYSQL|MONGO)(?:_?[A-Z].*)?"
)

FROM: Final = re.compile(r"\s*FROM\s", re.I)
EXPOSE: Final = re.compile(r"\s*EXPOSE\s+(?P<ports>.+?)\s*", re.I)
PORT: Final = re.compile(r"(?P<port>[0-9]{1,5})(?:/tcp)?")
# What `npm init` writes as the test command: it only fails.
NO_TEST: Final = 'echo "Error: no test specified" && exit 1'
SETTING_NAME: Final = r"[A-Z][A-Z0-9_]{0,63}"
SETTING_READ: Final = re.compile(rf"process\.env(?:\.|\[[\"'])({SETTING_NAME})(?![\w])")
SETTING_LINE: Final = re.compile(
    rf"\s*(?:export\s+)?(?P<name>{SETTING_NAME})\s*=(?!=)(?P<value>.*)"
)
WORKFLOW_SECRET: Final = re.compile(rf"\bsecrets\.({SETTING_NAME})\b")
CLOSED: Final = re.compile(r"""(?P<quote>["'`])(?:\\.|(?!(?P=quote))[^\\])*(?P=quote)\s*(?:#.*)?""")
ENV_FILE: Final = re.compile(r"\.env(?:\.[\w-]+)*", re.ASCII)
ENV_SAMPLES: Final = (".example", ".sample", ".template")


@dataclass(frozen=True)
class InTheApp:
    """A value found, and where."""

    value: object
    where: str


@dataclass(frozen=True)
class Question:
    """A value that a person has to give."""

    ask: str


type Value = InTheApp | Question


class ReadsAnApp(Protocol):
    def text(self, path: str, what: str) -> GitHubAnswer[str]: ...
    def names_in(self, folder: str) -> GitHubAnswer[tuple[str, ...]]: ...


@dataclass(frozen=True, kw_only=True)
class AppFacts:
    """`migration_command` is None when the app's manifest was read and holds none. `workflows` is
    None when they couldn't be read."""

    dockerfile: Value
    port: Value
    npm: Value
    commands: Value
    migration_command: Value | None
    migrations_path: Value
    health_path: Value
    running_commit_path: Value
    workflows: tuple[str, ...] | None
    workflow_secrets: tuple[str, ...]
    settings: tuple[str, ...]
    database_signs: tuple[str, ...]
    env_files: tuple[str, ...]
    whole: bool


def shown(name: str) -> str:
    """A file's name from the app, or fixed words for one that isn't safe to repeat."""
    return name if SHOWN.fullmatch(name) and not kinds_in(name) else NOT_SHOWN


def facts_in(app: ReadsAnApp, sources: Iterable[tuple[str, str]], whole: bool) -> AppFacts:
    """What the app's files say. `sources` are its source files, and `whole` whether each was
    read."""
    files = tuple(sources)
    dockerfile = app.text(DOCKERFILE, "the Dockerfile")
    manifest = app.text(MANIFEST, "the manifest")
    parsed = None if manifest.value is None else object_from(manifest.value)
    commands, migration_command = _commands(manifest, parsed)
    workflows, workflow_secrets = _workflows(app)
    env_files, given, env_whole = _env_files(app)
    read = {name for _, text in files for name in SETTING_READ.findall(text)}
    settings = _names(read | given)
    return AppFacts(
        dockerfile=_dockerfile(dockerfile),
        port=_port(dockerfile),
        npm=_npm(manifest),
        commands=commands,
        migration_command=migration_command,
        migrations_path=_migrations_path(app),
        health_path=_path(files, whole, HEALTH_NAMES, "answers 200 while it's healthy"),
        running_commit_path=_path(files, whole, COMMIT_NAMES, "reports its running commit"),
        workflows=workflows,
        workflow_secrets=workflow_secrets,
        settings=settings,
        database_signs=_database_signs(parsed, settings),
        env_files=env_files,
        whole=whole and env_whole,
    )


def _dockerfile(read: GitHubAnswer[str]) -> Value:
    if read.answer is Read.THE_ANSWER:
        return InTheApp(DOCKERFILE, "at the repository's root")
    if read.answer is Read.NOT_THERE:
        return Question(f"there's no {DOCKERFILE} at the repository's root: add one")
    return Question(f"the {DOCKERFILE} at the repository's root couldn't be used: {read.reason}")


def _port(read: GitHubAnswer[str]) -> Value:
    """The one port the Dockerfile's last stage exposes."""
    ask = "which port does the app listen on? A whole number, such as 3000"
    if read.value is None:
        return Question(ask)
    ports: dict[str, int] = {}
    for number, line in enumerate(read.value.splitlines(), start=1):
        if FROM.match(line):
            ports = {}
        elif exposed := EXPOSE.fullmatch(line):
            ports |= dict.fromkeys(exposed["ports"].split(), number)
    if len(ports) != 1:
        return Question(f"{ask}. The {DOCKERFILE} doesn't expose exactly one")
    [(text, number)] = ports.items()
    found = PORT.fullmatch(text)
    if found is None or not 0 < int(found["port"]) <= LARGEST_PORT:
        return Question(f"{ask}. The {DOCKERFILE} exposes one that isn't a plain number")
    return InTheApp(int(found["port"]), f"{DOCKERFILE}, line {number}")


def _npm(manifest: GitHubAnswer[str]) -> Value:
    if manifest.answer is Read.THE_ANSWER:
        return InTheApp(True, f"{MANIFEST} is at the repository's root")
    if manifest.answer is Read.NOT_THERE:
        return InTheApp(False, f"there's no {MANIFEST} at the repository's root")
    return Question(f"is it an npm project? true or false. {MANIFEST} couldn't be used")


def _commands(
    manifest: GitHubAnswer[str], parsed: dict[str, object] | None
) -> tuple[Value, Value | None]:
    """The npm module's commands that the manifest has a script for, and its migration command."""
    if manifest.answer is Read.NOT_THERE:
        return InTheApp((), f"there's no {MANIFEST}, so no npm command"), None
    scripts = None if parsed is None else parsed.get("scripts", {})
    if not isinstance(scripts, dict):
        why = f"{MANIFEST}'s scripts couldn't be read"
        ask = f"which of {', '.join(DECLARED)} may a model run? A list, or [] for none. {why}"
        return Question(ask), Question(f"does the app have migrations to run? {why}")
    where = f"{MANIFEST}'s scripts"
    given = {name for name, script in scripts.items() if script != NO_TEST}
    # Each command's last word is the script it runs: `npm test`, `npm run build`.
    found = tuple(name for name, command in DECLARED.items() if command.lead[-1] in given)
    migrations = [name for name, argv in MIGRATIONS.items() if argv[-1] in given]
    return InTheApp(found, where), InTheApp(migrations[0], where) if migrations else None


def _migrations_path(app: ReadsAnApp) -> Value:
    ask = "which folder of the repository holds the migrations? Such as db/migrations"
    there = [path for path in MIGRATION_FOLDERS if app.names_in(path).value]
    if len(there) != 1:
        return Question(ask)
    return InTheApp(there[0], "the folder is there")


def _path(
    files: tuple[tuple[str, str], ...], whole: bool, names: tuple[str, ...], does: str
) -> Value:
    """The one path in the app's source files that ends in one of `names`."""
    literal = re.compile(rf"[\"'`]((?:/[A-Za-z0-9._-]+)*/(?:{'|'.join(names)}))[\"'`]")
    found: dict[str, str] = {}
    for file, text in files:
        for match in literal.finditer(text):
            path = match[1]
            if path not in found and not kinds_in(path):
                line = text.count("\n", 0, match.start()) + 1
                found[path] = f"{shown(file)}, line {line}"
    ask = f"at which path does the app {does}? Such as /{names[0]}"
    if len(found) == 1:
        [(path, where)] = found.items()
        return InTheApp(path, f"{where}. Check that the app serves it at exactly this path")
    if found:
        listed = ", ".join(f"{path} ({where})" for path, where in list(found.items())[:5])
        return Question(f"{ask}. More than one was found: {listed}")
    return Question(f"{ask}. {'None was found' if whole else SOME_UNREAD}")


def _workflows(app: ReadsAnApp) -> tuple[tuple[str, ...] | None, tuple[str, ...]]:
    """The names of the app's workflow files, and of the secrets they use."""
    folder = WORKFLOWS.as_posix()
    listed = app.names_in(folder)
    if listed.answer is Read.NOT_THERE:
        return (), ()
    if listed.value is None:
        return None, ()
    names = [name for name in listed.value if name.endswith((".yml", ".yaml"))]
    read = [app.text(f"{folder}/{name}", "a workflow") for name in names]
    if any(each.value is None for each in read):
        return None, ()
    secrets = {name for each in read for name in WORKFLOW_SECRET.findall(each.value or "")}
    return tuple(shown(name) for name in names), _names(secrets)


def _env_files(app: ReadsAnApp) -> tuple[tuple[str, ...], set[str], bool]:
    """The env files at the root that aren't samples, the name of each setting that any of them
    gives, and whether each was read. No value is kept."""
    listed = app.names_in("").value
    names = [name for name in listed or () if ENV_FILE.fullmatch(name)]
    texts = [app.text(name, "an env file").value for name in names]
    given = {setting for text in texts for setting in _settings_in(text or "")}
    real = [shown(name) for name in names if not name.endswith(ENV_SAMPLES)]
    return tuple(real), given, listed is not None and None not in texts


def _settings_in(text: str) -> set[str]:
    """Each setting's name in an env file. A line inside a value of several lines names none."""
    names: set[str] = set()
    closes = ""
    for line in text.splitlines():
        if closes:
            closes = "" if closes in line.replace(f"\\{closes}", "") else closes
            continue
        if line.lstrip().startswith("-----BEGIN"):
            closes = "-----END"
            continue
        found = SETTING_LINE.fullmatch(line)
        if found is None:
            continue
        names.add(found["name"])
        value = found["value"].strip()
        # An escaped quote doesn't end a value, nor does one with more text after it.
        if value[:1] in ('"', "'", "`") and not CLOSED.fullmatch(value):
            closes = value[0]
        elif "-----BEGIN" in value and "-----END" not in value:
            closes = "-----END"
    return names


def _names(names: Iterable[str]) -> tuple[str, ...]:
    return tuple(sorted(name for name in names if not kinds_in(name)))


def _database_signs(
    parsed: Mapping[str, object] | None, settings: tuple[str, ...]
) -> tuple[str, ...]:
    """What in the app suggests it uses a database: the clients it depends on, and its settings."""
    sections = [(parsed or {}).get(section) for section in SECTIONS]
    named = {name for each in sections if isinstance(each, dict) for name in each}
    return (*sorted(named & DATABASE_CLIENTS), *filter(DATABASE_SETTING.fullmatch, settings))
