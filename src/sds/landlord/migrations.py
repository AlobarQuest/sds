"""The ask to run one member app's migrations on one of the client's databases (D-172, D-173). Its
body is checked against its contract before use (rule 30), the instance's caller's contract being
the authority (`landlord_migrate`).

- The app and the database are each picked from the asking client's own list (`created`), on the
  landlord's own knowledge alone (rule 18), and so is the repository the app is built from, which
  the hosting gives for the app: any of them not on that client's list is the one refusal, and
  nothing is fetched, built, or run. The instance sends no host, database name, or credential.
- The commit must be on the branch the hosting deploys the app from (`on_branch`): one that isn't
  is refused, `commit_not_on_branch`, and a branch read or a compare that fails is couldn't check.
  Either way nothing is fetched, built, or run, and nothing is journaled.
- The command is a name the npm toolchain module declares (`MIGRATIONS`, D-166), and the commit 40
  lowercase hex characters; an ask of another shape is `400`, and nothing runs.
- Asked again with an ask id whose run ended, it gives the first reply and runs nothing again
  (rule 21); one whose container's start was asked and whose end was never seen, a start Docker
  failed among them, is couldn't check each time, since it may have run; one that failed before
  the start was asked is tried whole again; an ask id recorded for another run is `400`
  (`journal`). One client's migrations
  take turns, so one ask id asked twice at once runs once.
- The build: the commit's files, in the folder the hosting builds the app from, fetched from GitHub
  by the landlord itself, by the commit, with a token from its own GitHub App for the one
  repository (D-173), never from files the instance sends. Its image is built from the member's own
  Dockerfile on the server's Docker, with no build argument and no secret (Infra Brain 2), and
  tagged with the commit, never `latest`, and labelled as a migration's, with its client and
  commit, so an image a restart left is found by its label (`left_images`). The migration runs
  from the built image, not in the build (Infra Brain 6).
- The run: one container from that image, the command alone, with the app's own settings as the
  hosting gives them, its database role among them, never the hosting's own access (D-172), on the
  client's apps network. Neither the settings nor the run's output is logged or replied (rule 23).
- Limits: the build and the run each take the landlord's migration limits (`MigrationSettings`),
  CPU, memory, and a time limit, which count against the client's share while either goes on
  (D-155); a build past its time limit is ended by closing its connection to Docker. One that would
  pass the share, or a client with no share or no hosting listed, is couldn't check. The
  container's labels give it a time limit, so a run the landlord left, by a restart, is removed by
  the reaper.
- Afterward, also on failure, the container and the image are removed, each named in a log line
  before it is (rule 25). A remove that fails is logged by name, and the answer stands.

A list, a record, or a vendor that fails is `503`, with its reason logged; no reason holds a
setting's value or the run's output.
"""

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_deploy import is_a_commit
from sds.identity_and_secrets.landlord_migrate import (
    APP_KEY,
    ASK_ID_KEY,
    ASK_KEYS,
    COMMAND_KEY,
    COMMIT_KEY,
    DONE_STATUS,
    EXIT_CODE_KEY,
    is_an_exit_code,
)
from sds.identity_and_secrets.landlord_replies import RESOURCE, is_a_name
from sds.landlord.answers import MALFORMED, Answer, couldnt_check, refused
from sds.landlord.asks import Landlord
from sds.landlord.clients import NOBODYS, Client, ListError
from sds.landlord.created import is_over_share, listed_clients
from sds.landlord.journal import EXIT_CODE, MIGRATION_KEYS, JournalError
from sds.landlord.launches import (
    CLIENT_LABEL,
    COMMIT_LABEL,
    CPU_LABEL,
    EXPIRES_LABEL,
    KIND_MIGRATION,
    LABEL,
    MEMORY_LABEL,
    Launches,
)
from sds.landlord.logs import log
from sds.landlord.members_code import commit_tar
from sds.landlord.on_branch import on_branch
from sds.landlord.settings import MigrationSettings
from sds.landlord.vendors import NewRun, VendorFailed
from sds.modules.toolchain.npm_commands import MIGRATIONS

NO_MIGRATIONS: Final = "the landlord has no migration limits set"
NO_SHARE: Final = "the client's list gives it no share of the server"
OVER_SHARE: Final = "the migration would pass the client's share of the server"
NO_HOSTING: Final = "the client's list gives it no hosting, so no apps network"
UNFINISHED: Final = "a run of this ask id was asked to start and never seen to end: it may have run"
TWO_REPOSITORIES: Final = "the hosting gave the app another repository to build than it checked"
NOT_AN_EXIT_CODE: Final = "Docker gave the run an exit code outside 0 to 255"
# A run's name, as `run_name` gives it.
MIGRATION_NAME: Final = re.compile(r"migration-[0-9a-f]{32}")


@dataclass(frozen=True)
class _Run:
    """One run asked, and what the landlord's own list gives for it."""

    client: str
    ask_id: str
    asked: dict[str, str]
    app: str


@dataclass(frozen=True)
class _Built:
    """What the run's image is built as and from: its name, the build's context, and the
    Dockerfile's path in it."""

    name: str
    context: bytes
    dockerfile: str


def run_name(client: str, ask_id: str) -> str:
    """The name of the run's container and of its image: a fingerprint of the client and the ask
    id, so one client's run never shares a name with another's."""
    given = json.dumps([client, ask_id])
    return "migration-" + hashlib.sha256(given.encode()).hexdigest()[:32]


def is_a_run_name(name: str) -> bool:
    return MIGRATION_NAME.fullmatch(name) is not None


def run_image(name: str, commit: str) -> str:
    """The image a run named `name` is built as: its name, tagged with the commit."""
    return f"{name}:{commit}"


def answer_migrate_ask(landlord: Landlord, path: str, client: str, body: bytes) -> Answer:
    """The answer to `client`'s ask to run a member app's migrations, with `body`."""
    given = object_from(body) or {}
    resource = given.get(RESOURCE)
    if set(given) != ASK_KEYS or not is_a_name(resource):
        return Answer(MALFORMED)
    checked = {key: value for key, value in given.items() if type(value) is str}
    if len(checked) != len(given) or not _is_shaped(checked):
        return Answer(MALFORMED, resource=resource)
    try:
        listed = listed_clients(landlord.clients, landlord.launches.journal).get(client, NOBODYS)
        app = listed.apps.get(checked[APP_KEY])
        if app is None or listed.databases.get(checked[RESOURCE]) is None:
            return refused(resource)
        if landlord.migrations is None:
            return couldnt_check(resource, NO_MIGRATIONS)
        run = _Run(client, checked[ASK_ID_KEY], _recorded(checked), app)
        with landlord.launches.lock(f"migrations {client}"):
            return _migrate(landlord, landlord.migrations, listed, run)
    except (ListError, JournalError, VendorFailed) as error:
        # Not swallowed: couldn't check is answered 503, and its reason, which holds no setting's
        # value and never the run's output, goes to the log line.
        return couldnt_check(resource, str(error))


def _is_shaped(given: Mapping[str, str]) -> bool:
    return (
        is_a_name(given[APP_KEY])
        and is_a_name(given[ASK_ID_KEY])
        and is_a_commit(given[COMMIT_KEY])
        and given[COMMAND_KEY] in MIGRATIONS
    )


def _recorded(asked: Mapping[str, str]) -> dict[str, str]:
    """What the journal records the run was asked for, by its keys."""
    return {
        "app": asked[APP_KEY],
        "resource": asked[RESOURCE],
        "command": asked[COMMAND_KEY],
        "commit": asked[COMMIT_KEY],
    }


def _migrate(landlord: Landlord, limits: MigrationSettings, client: Client, run: _Run) -> Answer:
    resource = run.asked["resource"]
    launches = landlord.launches
    record = launches.journal.read_migration(run.client, run.ask_id)
    if record is not None:
        if {key: record[key] for key in MIGRATION_KEYS} != run.asked:
            return Answer(MALFORMED, resource=resource)
        code = record[EXIT_CODE]
        return couldnt_check(resource, UNFINISHED) if code is None else _done(run, code)
    if client.hosting is None:
        return couldnt_check(resource, NO_HOSTING)
    commit = run.asked["commit"]
    repository = on_branch(landlord.hosting, launches.code, client, run.app, resource, commit)
    if isinstance(repository, Answer):
        return repository
    source = landlord.hosting.app_source(run.app)
    if source.repository != repository.full_name:
        return couldnt_check(resource, TWO_REPOSITORIES)
    name = run_name(run.client, run.ask_id)
    with launches.lock(f"client {run.client}"):
        over = _over_share(launches, run.client, client, limits)
        if over is not None:
            return couldnt_check(resource, over)
        launches.migrating[name] = (run.client, limits.cpu_millicores, limits.memory_mib)
    try:
        context = commit_tar(launches.code, repository, commit, under=source.folder)
        built = _Built(name, context, source.dockerfile)
        code = _build_and_run(landlord, limits, client.hosting.apps_network, run, built)
    finally:
        launches.migrating.pop(name, None)
    return _done(run, code)


def _over_share(
    launches: Launches, name: str, client: Client, limits: MigrationSettings
) -> str | None:
    if client.share is None:
        return NO_SHARE
    if is_over_share(launches, name, client.share, limits.cpu_millicores, limits.memory_mib):
        return OVER_SHARE
    return None


def _build_and_run(
    landlord: Landlord, limits: MigrationSettings, network: str, run: _Run, built: _Built
) -> int:
    """Builds the commit's image, runs the command once from it, and removes both, whatever
    happens; the run's exit code."""
    launches, docker, name = landlord.launches, landlord.launches.docker, built.name
    commit = run.asked["commit"]
    image = run_image(name, commit)
    if docker.inspect(name) is not None:
        # A run of this name left before its record, by a failure or a restart, is this run's own
        # and never started, so it's removed and made again.
        remove_run(launches, name, image, "what a migration left part way")
    try:
        docker.build_image(
            image,
            built.context,
            built.dockerfile,
            cpu_millicores=limits.cpu_millicores,
            memory_mib=limits.memory_mib,
            timeout=limits.seconds,
            labels={LABEL: KIND_MIGRATION, CLIENT_LABEL: run.client, COMMIT_LABEL: commit},
        )
        expiry = launches.now() + timedelta(seconds=limits.seconds)
        new = NewRun(
            image=image,
            command=MIGRATIONS[run.asked["command"]],
            environment=landlord.hosting.app_settings(run.app),
            labels={
                LABEL: KIND_MIGRATION,
                CLIENT_LABEL: run.client,
                COMMIT_LABEL: commit,
                EXPIRES_LABEL: expiry.isoformat(),
                CPU_LABEL: str(limits.cpu_millicores),
                MEMORY_LABEL: str(limits.memory_mib),
            },
            network=network,
            cpu_millicores=limits.cpu_millicores,
            memory_mib=limits.memory_mib,
        )
        docker.create_run(name, new)
        launches.journal.write_migration(run.client, run.ask_id, run.asked, None)
        docker.start(name)
        code = docker.wait(name, limits.seconds)
        if not is_an_exit_code(code):
            raise VendorFailed(NOT_AN_EXIT_CODE)
        launches.journal.write_migration(run.client, run.ask_id, run.asked, code)
    finally:
        remove_run(launches, name, image, "a migration's run is over")
    return code


def remove_run(launches: Launches, name: str, image: str, why: str) -> None:
    """Removes the run's container, then its image, each named in a log line before it is (rule
    25). A remove that fails is logged by name, and what was asked stands."""
    docker = launches.docker
    for what, remove, removed in (
        ("container", docker.remove_container, name),
        ("image", docker.remove_image, image),
    ):
        log(f"removing a migration's {what}: {why}", name=removed)
        try:
            remove(removed)
        except VendorFailed as error:
            # Not swallowed: the run's answer stands, and the one left is logged by name with a
            # reason that holds no secret, for the Warden to remove.
            log(f"a migration's {what} can't be removed", name=removed, reason=str(error))


def _done(run: _Run, code: int) -> Answer:
    body = {RESOURCE: run.asked["resource"], ASK_ID_KEY: run.ask_id, EXIT_CODE_KEY: code}
    return Answer(DONE_STATUS, body, run.asked["resource"])
