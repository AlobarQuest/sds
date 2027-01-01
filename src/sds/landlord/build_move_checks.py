"""What a move to the landlord's build checks before it changes anything (`move_build`). It gives
every reason it finds at once. One is a refusal (`MoveRefused`). When all it has is checks that
couldn't tell, it's couldn't check (`CouldntCheck`).

- Whose it is: an app that the landlord's record gives the client, and that Coolify builds. Its
  repository and its domains are the client's own, and no takeover's move of it is under way.
- That a new application loses nothing of it: no storage of its own, no setting that the new one
  wouldn't have (`coolify_copies`), no variable whose value the hosting hides, and none that the
  build alone gets or that the Dockerfile takes as an `ARG`, since the landlord's build gets none.
- That it can be built and run here: a Dockerfile that the classic builder builds, at the commit
  that runs now, which is on its branch; and room in the client's share for a second copy with a
  build beside it.
- How it runs: one healthy container, on the client's own network, that serves each of its domains
  and answers there.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Final

from sds.checks.classic_builder import arguments_of
from sds.identity_and_secrets.landlord_launch import CPU_KEY, MEMORY_KEY
from sds.landlord.app_copies import Variable
from sds.landlord.app_images import dockerfile_that_builds
from sds.landlord.app_sources import new_image_name, own_app, own_from, source_record
from sds.landlord.app_standing import commit_in, containers_of
from sds.landlord.asks import NO_LIMITS
from sds.landlord.build_moves import BuildMove, State
from sds.landlord.clients import Client, Hosting, ListError
from sds.landlord.created import APP, KIND, UUID, read_records
from sds.landlord.docker_moving import Stood
from sds.landlord.journal import CLIENT, JournalError
from sds.landlord.members_code import commit_tar
from sds.landlord.move_checks import RESTING, MoveRefused, Reasons, address_of
from sds.landlord.move_fitness import apps_setup, names_in, where_its_code_is
from sds.landlord.move_steps import MoveSteps
from sds.landlord.settings import MigrationSettings
from sds.landlord.share import is_over_share
from sds.landlord.take_over_run import CouldntCheck
from sds.landlord.vendors import AppSource, BuildFailed, VendorFailed

BY_HAND: Final = (
    "the landlord's list gives the app by hand, so it has no record to switch:"
    " docs/operations/move-to-the-landlords-build.md says what to do"
)
NOT_THE_CLIENTS: Final = "no app of the client's has the name"
# The labels that say which port of a container's the proxy reaches.
SERVERS_PORT: Final = re.compile(r"traefik\.http\.services\.[^.]+\.loadbalancer\.server\.port")


@dataclass(frozen=True)
class ReadyToBuild:
    """What the checks found: the record that the move begins with, and the names of the variables
    that Coolify's build was given and the landlord's isn't."""

    record: dict[str, Any]
    not_in_the_build: tuple[str, ...]


@dataclass(frozen=True)
class _Whose:
    """The client, its place at the hosting, the app's uuid, and the limits on a build."""

    client: Client
    hosting: Hosting
    app: str
    build: MigrationSettings


@dataclass(frozen=True)
class BuildMoveChecks:
    steps: MoveSteps
    client: str
    app: str

    def ready(self, before: BuildMove | None) -> ReadyToBuild:
        """What the move begins with. `before` is the record of the same app's move that was put
        back, whose new application is used again."""
        whose, reasons = self._whose(), Reasons()
        hosting, old = self.steps.landlord.hosting, whose.app
        stood: list[Stood] = []
        sources: list[AppSource] = []
        variables: list[Variable] = []
        reasons.about("its containers", lambda: self._container(whose, stood))
        reasons.about("its storage", lambda: self._storage(old))
        reasons.about("a takeover's move of it", lambda: self._takeover(old))
        reasons.about("whose its code is", lambda: where_its_code_is(hosting, whose.client, old))
        reasons.about("where it's built from", lambda: self._source(old, sources))
        reasons.about("its variables", lambda: self._variables(old, variables))
        reasons.about("its new application", lambda: self._new(whose, before))
        reasons.about("its own addresses", lambda: self._answers(old))
        reasons.about("its settings", lambda: self._settings(old))
        for each in stood:
            reasons.about("how it runs", lambda it=each: self._runs(old, it))
            reasons.about("the share", lambda it=each: self._share(whose, it))
        commit = commit_in(stood[0].container.image) if stood else None
        image = new_image_name() if before is None else before.record["source"]["image"]
        records = [source_record(each, image) for each in sources]
        if commit is not None:
            for record in records:
                reasons.about(
                    "its build", lambda it=record: self._builds(whose, it, commit, variables)
                )
        if reasons.found and not reasons.refuses:
            raise CouldntCheck("; ".join(reasons.found))
        reasons.stop_here()
        try:
            record = self._begins_with(whose, before, records[0], commit)
        except VendorFailed as error:
            raise CouldntCheck(f"how it's set couldn't be checked: {error}") from None
        given = sorted(each.name for each in variables if each.is_for_the_build)
        return ReadyToBuild(record, tuple(given))

    def _begins_with(
        self,
        whose: _Whose,
        before: BuildMove | None,
        source: dict[str, Any],
        commit: str | None,
    ) -> dict[str, Any]:
        hosting, now = self.steps.landlord.hosting, self.steps.landlord.launches.now().isoformat()
        limits = hosting.app_setup(whose.app).limits
        return {
            CLIENT: self.client,
            "app": self.app,
            "state": State.MOVING.value,
            "old": whose.app,
            # One that was deleted since is made again.
            "new": None if before is None else self._new_named(whose),
            "asked_at": None,
            "named": new_name(self.app),
            "stopping": None,
            "commit": commit,
            "source": source,
            "domains": list(hosting.app_domains(whose.app)),
            CPU_KEY: limits.cpu_millicores,
            MEMORY_KEY: limits.memory_mib,
            "started_at": now,
            "changed_at": now,
        }

    def _whose(self) -> _Whose:
        """Whose the app is, or `MoveRefused`: each other check goes by it."""
        landlord = self.steps.landlord
        journal = landlord.launches.journal
        try:
            listed = landlord.clients.read()
            if self.client not in listed:
                raise MoveRefused("the landlord's list doesn't name the client")
            client = listed[self.client]
            record = read_records(journal).for_client(self.client).get(self.app)
            if record is None or record[CLIENT] != self.client:
                raise MoveRefused(BY_HAND if self.app in client.apps else NOT_THE_CLIENTS)
            if record[KIND] != APP:
                raise MoveRefused(f"it isn't a member's app: it's the client's {record[KIND]}")
            if record[UUID] is None:
                raise MoveRefused("its create is unfinished: that has to be asked for again first")
            if own_app(journal, self.client, self.app) is not None:
                raise MoveRefused("the landlord builds the app already")
        except (ListError, JournalError) as error:
            raise CouldntCheck(f"whose the app is couldn't be checked: {error}") from None
        if client.hosting is None or client.share is None:
            raise MoveRefused("the landlord's list gives the client no hosting, or no share")
        if landlord.migrations is None:
            raise MoveRefused(NO_LIMITS)
        return _Whose(client, client.hosting, record[UUID], landlord.migrations)

    def _container(self, whose: _Whose, stood: list[Stood]) -> Iterator[str]:
        """Reads the app's one container into `stood`."""
        docker = self.steps.docker
        running = [each for each in containers_of(docker, whose.app) if each.running]
        if len(running) != 1:
            yield f"the app has {len(running)} running containers here, and should have one"
            return
        found = docker.stood(running[0].id)
        if found is None:
            raise VendorFailed("the app's container went while it was read")
        stood.append(found)
        if len(self.steps.landlord.hosting.app_places(whose.app)) != 1:
            yield "the app is set to run in more than one place"
        if set(found.container.networks) != {whose.hosting.apps_network}:
            yield "the app isn't on the client's own network for its apps alone"
        if commit_in(found.container.image) is None:
            yield "the app's image doesn't say the one full commit it runs"

    def _storage(self, old: str) -> Iterator[str]:
        if storage := self.steps.landlord.hosting.app_storage(old):
            at = _said([each.mount_path for each in storage])
            yield f"the app has storage of its own, which a new application wouldn't have: {at}"

    def _takeover(self, old: str) -> Iterator[str]:
        moves = self.steps.records.read()
        if moves.is_unsure_of(self.client):
            yield f"a takeover's move's record is damaged: {'; '.join(moves.damaged)}"
        if any(each.app == old and each.state not in RESTING for each in moves.whole):
            yield "its takeover's move, or the put-back of it, is under way: finish that first"

    def _source(self, old: str, sources: list[AppSource]) -> Iterator[str]:
        sources.append(self.steps.landlord.hosting.app_source(old))
        yield from ()

    def _variables(self, old: str, variables: list[Variable]) -> Iterator[str]:
        variables += self.steps.landlord.hosting.copied_variables(old)
        if hidden := [each.name for each in variables if each.is_hidden]:
            yield f"variables whose value the hosting hides: {_said(hidden)}"
        if alone := [each.name for each in variables if each.is_for_the_build_alone]:
            yield f"variables for the build alone, which the landlord's doesn't get: {_said(alone)}"

    def _new(self, whose: _Whose, before: BuildMove | None) -> Iterator[str]:
        """Whether the hosting has an application of the new one's name that no record gives."""
        found = self._new_named(whose)
        if found is not None and (before is None or before.new not in (None, found)):
            yield (
                f"the hosting has an application named {new_name(self.app)} that no move of the app"
                " made"
            )

    def _new_named(self, whose: _Whose) -> str | None:
        return self.steps.landlord.hosting.app_named(
            whose.hosting.project, whose.hosting.environment, new_name(self.app)
        )

    def _settings(self, old: str) -> Iterator[str]:
        lost = self.steps.landlord.hosting.app_copy(old).would_lose
        if lost:
            yield f"settings that the new application wouldn't have: {_said(lost)}"

    def _runs(self, old: str, stood: Stood) -> Iterator[str]:
        hosting, labels = self.steps.landlord.hosting, stood.container.labels
        yield from apps_setup(hosting, old, stood, keeps_host_entries=True)
        ports = {value for key, value in labels.items() if SERVERS_PORT.fullmatch(key)}
        if ports - {str(hosting.app_copy(old).port)}:
            yield "one of the app's domains is served from another port than the app's first"
        if not set(address_of(hosting, old).hosts) <= names_in(labels):
            yield "the app's container doesn't serve each of its domains: deploy it again"

    def _share(self, whose: _Whose, stood: Stood) -> Iterator[str]:
        cpu = stood.limits.cpu_millicores + whose.build.cpu_millicores
        memory = stood.limits.memory_mib + whose.build.memory_mib
        launches = self.steps.landlord.launches
        if is_over_share(launches, self.client, whose.client, cpu, memory):
            yield (
                "the client's share has no room for a second copy of the app with a build beside"
                f" it: {cpu} millicores and {memory} MiB more"
            )

    def _builds(
        self, whose: _Whose, source: dict[str, Any], commit: str, variables: Sequence[Variable]
    ) -> Iterator[str]:
        code = self.steps.landlord.launches.code
        own = own_from(self.client, self.app, whose.app, source)
        deployed_from = own.source.deployed_from
        repository = whose.client.repository_named(deployed_from.repository)
        if repository is None:
            # Whose its code is refuses it.
            return
        if not code.is_on_branch(repository, deployed_from.branch, commit):
            yield "the commit the app runs isn't on its branch"
            return
        context = commit_tar(code, repository, commit, under=own.source.folder)
        try:
            text = dockerfile_that_builds(own, context)
        except BuildFailed as error:
            # Not swallowed: it's a reason to refuse, which says what the Dockerfile needs.
            yield f"the landlord can't build the app's Dockerfile: {error}"
            return
        taken = arguments_of(text)
        if given := [each.name for each in variables if each.is_for_the_build]:
            if both := taken & set(given):
                yield f"variables that the Dockerfile takes as an ARG: {_said(both)}"

    def _answers(self, old: str) -> Iterator[str]:
        address_of(self.steps.landlord.hosting, old).ask(self.steps.outbound)
        yield from ()


def new_name(app: str) -> str:
    """The hosting's name for the new application. No name the landlord gives has a space in it, so
    it's never another resource's."""
    return f"{app} (built by the landlord)"


def _said(names: Sequence[str] | frozenset[str]) -> str:
    return ", ".join(sorted(names))
