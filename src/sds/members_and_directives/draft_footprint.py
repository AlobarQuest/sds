"""A draft of the file `sds-onboard` takes (`onboarding_file`), from what an app's files say.

Each value has a comment above it that says where it was found. One that wasn't found is written as
`["?"]`, under its question: no key of the file takes that, so `sds-onboard` refuses a draft with a
question left. The landlord's names, every limit, and whether the checks hold a production secret
are always questions, since nothing in an app says them. Once each question is answered, the file is
onboarding's entry as it is.

What the file has no key for, the Dockerfile and the app's checks, is in its comments.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from sds.identity_and_secrets.landlord_create_app import is_a_branch
from sds.members_and_directives.found_in_app import AppFacts, InTheApp, Question, Value
from sds.members_and_directives.onboarding_file import (
    APP,
    CHANGE_MANAGER,
    CHECKS_HOLD_SECRETS,
    COMMANDS,
    CREATES,
    DATABASES,
    DEPLOYS,
    MIGRATIONS,
    NETWORKS,
    NPM,
)
from sds.modules.github.repository import Repository

OPEN: Final = '["?"]'
CPU: Final = Question("the most CPU it may use, in thousandths of a core, such as 500")
MEMORY: Final = Question("the most memory it may use, in MiB, such as 256")
LANDLORDS: Final = "the landlord's name for"

INTRODUCTION: Final = f"""\
# A draft of onboarding's file, from a clone of the app's repository. None of it is on the record.
#
# Every {OPEN} is a question for a person, asked in the comment above it. Put the answer in its
# place. sds-onboard refuses this file while a question is left.
#
# If the app doesn't deploy, take out [{DEPLOYS}], [{MIGRATIONS}], and [{CREATES}.{APP}]."""


@dataclass
class _Draft:
    lines: list[str] = field(default_factory=lambda: [INTRODUCTION, ""])
    questions: int = 0

    def says(self, *comments: str) -> None:
        self.lines += [f"# {comment}" for comment in comments]

    def table(self, name: str, *comments: str) -> None:
        self.lines.append("")
        self.says(*comments)
        self.lines.append(f"[{name}]")

    def value(self, key: str, value: Value) -> None:
        if isinstance(value, InTheApp):
            self.says(f"Found: {value.where}.")
            self.lines.append(f"{key} = {_toml(value.value)}")
            return
        self.says(f"Question: {value.ask}{'' if value.ask.endswith('?') else '.'}")
        self.lines.append(f"{key} = {OPEN}")
        self.questions += 1

    def values(self, values: Mapping[str, Value]) -> None:
        for key, value in values.items():
            self.value(key, value)


@dataclass(frozen=True)
class DraftFootprint:
    text: str
    questions: int


def draft_footprint(
    facts: AppFacts,
    *,
    branch: str,
    repository: Repository | None,
    host: str | None,
    change_manager_port: int,
) -> DraftFootprint:
    """The draft, for the app of `repository` whose default branch is `branch`, deployed at `host`
    if it's deployed."""
    draft = _Draft()
    draft.value("member", Question("SDS's name for the member, such as app-a"))
    cloned = "the address the clone came from"
    draft.values(
        {
            "owner": Question("the GitHub account that owns the repository")
            if repository is None
            else InTheApp(repository.owner, cloned),
            "repository": Question("the repository's name on GitHub")
            if repository is None
            else InTheApp(repository.name, cloned),
            "resource": Question(f"{LANDLORDS} the repository"),
            NPM: facts.npm,
        }
    )
    draft.says(*_checks(facts))
    draft.value(
        CHECKS_HOLD_SECRETS,
        Question(
            "does any workflow that runs on a pushed branch hold a production secret? true or"
            " false. A test-only secret, and one that only a deploy from the default branch uses,"
            " are false"
        ),
    )
    draft.value(COMMANDS, facts.commands)
    draft.value(
        DATABASES,
        Question(
            f'{LANDLORDS} each of its databases, such as ["app-a-db"], or []. {_signs(facts)}'
        ),
    )
    if facts.migration_command is None:
        draft.says("No migrations: the app has no script SDS runs them with.")
    elif isinstance(facts.migration_command, Question):
        ask = (
            f"{facts.migration_command.ask}. If not, take this line out. If so, put in its place"
            ' { command = "migrate", path = "db/migrations", databases = ["app-a-db"] }, with the'
            " app's own folder and databases"
        )
        draft.value(MIGRATIONS, Question(ask))
    _deploys(draft, facts, host)
    if isinstance(facts.migration_command, InTheApp):
        draft.table(MIGRATIONS)
        draft.values(
            {
                "command": facts.migration_command,
                "path": facts.migrations_path,
                DATABASES: Question("the databases they run on, by their names above"),
            }
        )
    _creates(draft, facts, branch, change_manager_port)
    return DraftFootprint("\n".join(draft.lines) + "\n", draft.questions)


def _checks(facts: AppFacts) -> list[str]:
    if facts.workflows is None:
        return ["The app's checks: its workflows couldn't be read."]
    if not facts.workflows:
        return ["The app's checks: no workflow was found."]
    secrets = f"They use these secrets: {', '.join(facts.workflow_secrets)}."
    return [
        f"The app's checks: found in its workflows, {', '.join(facts.workflows)}.",
        secrets if facts.workflow_secrets else "They name no secret by itself.",
    ]


def _signs(facts: AppFacts) -> str:
    if not facts.database_signs:
        return "Nothing found says that it uses one"
    return f"It may use one: it names {', '.join(facts.database_signs)}"


def _deploys(draft: _Draft, facts: AppFacts, host: str | None) -> None:
    where: Value = (
        Question("the app's host, such as app.example.com, with no https://")
        if host is None
        else InTheApp(host, "the address this was run with")
    )
    draft.table(DEPLOYS)
    draft.values(
        {
            "app": Question(f"{LANDLORDS} the app"),
            "running_commit_host": where,
            "running_commit_path": facts.running_commit_path,
            "health_host": where,
            "health_path": facts.health_path,
        }
    )


def _creates(draft: _Draft, facts: AppFacts, branch: str, change_manager_port: int) -> None:
    draft.table(CREATES)
    instance_network, apps_network = NETWORKS
    draft.values(
        {
            instance_network: Question("the client's instance network, by the landlord's name"),
            apps_network: Question("the client's apps network, by the landlord's name"),
            DATABASES: Question(
                "which of the databases does onboarding create? {} for none, or such as"
                " { app-a-db = { cpu_millicores = 250, memory_mib = 256 } }"
            ),
        }
    )
    draft.table(f"{CREATES}.{CHANGE_MANAGER}")
    port = InTheApp(change_manager_port, "the port SDS's Change Manager listens on")
    draft.values({"port": port, "cpu_millicores": CPU, "memory_mib": MEMORY})
    dockerfile = facts.dockerfile
    built = (
        f"The app is built from its {dockerfile.value}, found {dockerfile.where}."
        if isinstance(dockerfile, InTheApp)
        else f"The app is built from its Dockerfile: {dockerfile.ask}."
    )
    draft.table(
        f"{CREATES}.{APP}",
        "Take this table out if the app is on the landlord's list already.",
        built,
    )
    default = (
        InTheApp(branch, "the clone's default branch")
        if is_a_branch(branch)
        else Question("the branch to deploy: the landlord takes no branch named as the clone's is")
    )
    draft.values(
        {"branch": default, "port": facts.port, "cpu_millicores": CPU, "memory_mib": MEMORY}
    )


def _toml(value: object) -> str:
    """A value as TOML writes it. JSON's text, numbers, and lists of text are TOML's too."""
    return json.dumps(list(value) if isinstance(value, tuple) else value)
