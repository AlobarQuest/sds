"""The steps of a move to the landlord's build, and of its way back (`move_build`). Each can be done
again (rule 21): it looks at what's there first, and does only what isn't done.

One handover serves both ways: `to` takes over from `by`, which serves until then. There's no moment
at which neither serves, since both do for a while, at the same commit:

1. `to` runs at the commit, healthy, with no domain.
2. The hosting gives `to` the domains while `by` still holds them, and `to` is started again. The
   proxy goes by a container's labels, which the hosting writes as the container is made: `by`'s
   container has its own all along, and `to`'s new one has them too. Each application's routers are
   named by its own uuid, so the two never define one router in two ways.
3. Each of the app's own addresses answers, and the landlord's record names `to`.
4. `by` is stopped, and each address answers again. If one doesn't, `by` is started again: by the
   same run, or by the next one when that run ended first. The move's record says which one is being
   stopped, so that a later run lets that end first.
5. Only then does the hosting take the domains from `by`. Until `to` held them, that could have had
   the hosting take away a DNS record of its own making.

When the hosting doesn't have `by` any more (`build_move_left`), `to` takes over in the same way.
Steps 4 and 5 then come down to this: nothing of `by` runs, and each address answers.

The Warden's stop is read before each step that changes what runs or what serves (rule 35). A run
that meets it, or that fails, ends where it is, with at least one of the two running. That may be
the one that doesn't answer, when the run ends in step 4 before `by` is started again.

The new application is never started while the hosting names another image for it than the
landlord's own (`check_its_name`): it would run other code, with the app's settings and domains. A
tag of another commit is put right first (`name_it`).

The new application is made at most once: an unfinished create is finished with the one that the
hosting has under its name, or asked for again once it has settled, as `create_asks` does.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from sds.landlord.app_copies import AppCopy, differing
from sds.landlord.app_images import check_its_name, deploy_own, name_it
from sds.landlord.app_standing import commit_in, containers_of
from sds.landlord.asks import NO_LIMITS
from sds.landlord.build_moves import BuildMove, with_state, write_build_move
from sds.landlord.clients import Client, Hosting
from sds.landlord.create_asks import SETTLE, check_no_push_deploys
from sds.landlord.docker_moving import HEALTHY
from sds.landlord.logs import log
from sds.landlord.move_checks import address_of
from sds.landlord.move_fitness import names_in
from sds.landlord.move_steps import SETTLE_SECONDS, HeldUp, MoveSteps
from sds.landlord.own_address import hosts_of
from sds.landlord.take_over_run import CouldntCheck
from sds.landlord.vendors import BuildFailed, NewResource, NothingMade, VendorFailed

# How long the addresses have to answer once one of the two is stopped: nothing else serves then.
ALONE_SECONDS: Final = 60
# What the new application has otherwise than the old one, and is meant to.
ITS_BUILD: Final = frozenset({"build_pack"})


@dataclass(frozen=True)
class BuildMoveSteps:
    steps: MoveSteps
    move: BuildMove

    @property
    def _place(self) -> tuple[Client, Hosting]:
        client = self.steps.landlord.clients.read()[self.move.client]
        if client.hosting is None:
            raise CouldntCheck("the landlord's list gives the client no hosting")
        return client, client.hosting

    def write(self, **changed: object) -> BuildMove:
        """Writes the move's record with `changed` in place of its values."""
        launches = self.steps.landlord.launches
        changes = with_state(self.move, self.move.state, **changed)
        return write_build_move(launches.journal, launches.now(), changes.record)

    def check_the_stop(self) -> None:
        self.steps.check_the_stop(self.move.client)

    def made(self) -> BuildMove:
        """The move, once the hosting has its new application."""
        found = self.found()
        if found.new is not None:
            return found
        self.check_the_stop()
        landlord = self.steps.landlord
        _, hosting = self._place
        cpu, memory = found.limits
        new = NewResource(
            name=found.record["named"],
            project=hosting.project,
            environment=hosting.environment,
            server=hosting.server,
            destination=hosting.apps_destination,
            cpu_millicores=cpu,
            memory_mib=memory,
        )
        port = landlord.hosting.app_copy(found.old).port
        asked = BuildMoveSteps(self.steps, found)
        asked.write(asked_at=landlord.launches.now().isoformat())
        log("the hosting is asked for the new application", app=found.app, named=new.name)
        try:
            uuid = landlord.hosting.create_app(new, found.record["source"]["image"], port, (), ())
        except NothingMade:
            asked.write(asked_at=None)
            raise
        return asked.write(new=uuid, asked_at=None)

    def found(self) -> BuildMove:
        """The move, with the new application that the hosting made for it, if it did. One that it
        may still be making is waited for."""
        if self.move.new is not None or self.move.asked_at is None:
            return self.move
        return self.write(new=self.new_one(), asked_at=None)

    def new_one(self) -> str | None:
        """The uuid of the new application, from the record, or from the hosting when its answer to
        the create was never read; None when there's none. It writes nothing."""
        if self.move.new is not None or self.move.asked_at is None:
            return self.move.new
        settled = self.move.asked_at + SETTLE
        _, hosting = self._place
        uuids: list[str | None] = []

        def look() -> str | None:
            named = self.move.record["named"]
            uuid = self.steps.landlord.hosting.app_named(
                hosting.project, hosting.environment, named
            )
            if uuid is None and self.steps.landlord.launches.now() < settled:
                return "the hosting may still be making the new application"
            uuids.append(uuid)
            return None

        self.steps.pace.until(look, SETTLE.total_seconds() + SETTLE_SECONDS)
        return uuids[-1]

    def give_settings(self, new: str) -> None:
        """Gives the new application the old one's settings, and reads them back."""
        hosting = self.steps.landlord.hosting
        wanted = hosting.app_copy(self.move.old)
        if wanted.would_lose:
            raise HeldUp(
                "the app's settings changed since the move began, and the new application wouldn't"
                f" have: {', '.join(sorted(wanted.would_lose))}"
            )

        def differs(has: AppCopy) -> list[str]:
            # One that either has alone differs too: it was cleared on the other.
            keys = {*wanted.settings, *has.settings}
            wrong = {key for key in keys if has.settings.get(key) != wanted.settings.get(key)}
            return sorted(wrong | (set(has.would_lose) - ITS_BUILD))

        has = hosting.app_copy(new)
        if differs(has):
            self._stop_for_a_change(new, serves=self.move.old)
            cleared = dict.fromkeys(set(has.settings) - set(wanted.settings))
            hosting.give_settings(new, {**wanted.settings, **cleared})
            if left := differs(hosting.app_copy(new)):
                raise HeldUp(
                    f"the new application's settings aren't the old one's: {', '.join(left)}"
                )
        check_no_push_deploys(self.steps.landlord, new)

    def give_variables(self, by: str, to: str) -> None:
        """Gives `to` each variable of `by`'s that it doesn't have just so, and reads them back.
        Names alone are ever said (rule 23)."""
        hosting = self.steps.landlord.hosting
        given = hosting.copied_variables(by)
        if hidden := sorted(each.name for each in given if each.is_hidden):
            raise HeldUp(f"variables whose value the hosting hides: {', '.join(hidden)}")
        missing = set(differing(given, hosting.copied_variables(to)))
        if missing:
            self._stop_for_a_change(to, serves=by)
            log("variables are copied", app=self.move.app, to=to, names=sorted(missing))
            hosting.give_variables(to, [each for each in given if each.name in missing])
        found = hosting.copied_variables(to)
        if left := differing(given, found):
            raise HeldUp(f"variables that didn't come over as they are: {', '.join(left)}")
        # One that's only on the old application was taken off the new one since, by hand.
        if to != self.move.old and (more := {e.name for e in found} - {e.name for e in given}):
            raise HeldUp(
                "the new application has variables that the old one doesn't:"
                f" {', '.join(sorted(more))}"
            )

    def build(self, new: str) -> None:
        """Has the new application run the commit's image, by the one build path of a deploy."""
        landlord = self.steps.landlord
        client, _ = self._place
        own = self.move.own(new)
        repository = client.repository_named(own.source.deployed_from.repository)
        if repository is None:
            raise HeldUp("the app's repository isn't on the client's list any more")
        if landlord.migrations is None:
            raise HeldUp(NO_LIMITS)
        self.steps.wait_for_deployments_of(new)
        self.check_the_stop()
        limits, pace = landlord.migrations, self.steps.pace
        commit, launches = self.move.commit, landlord.launches
        hosting, place = landlord.hosting, launches.next_place()
        try:
            deploy_own(launches, hosting, limits, client, own, repository, commit, pace, place)
        except BuildFailed as error:
            raise HeldUp(f"the landlord's build of the app failed: {error}") from None

    def hand_over(
        self,
        *,
        to: str,
        by: str,
        switch: Callable[[], None],
        asks_first: bool = True,
        by_is_gone: bool = False,
        switched: bool = False,
    ) -> None:
        """Has `to` serve in place of `by`, as this module says. `switch` has the landlord's record
        name `to`. With `asks_first` false the addresses needn't answer while both serve, for a
        `by` that runs and doesn't answer. A `by` that the hosting doesn't have any more needs no
        stop, holds no domain, and can't be started again. `switched` is whether the landlord's
        record named `to` already, so that an earlier run may have stopped `by`."""
        hosting = self.steps.landlord.hosting
        alone = switched and not by_is_gone and self._why_not_up(by, serving=True) is not None
        try:
            self._have_serve(to, by, (ALONE_SECONDS if alone else SETTLE_SECONDS), asks_first)
        except (CouldntCheck, VendorFailed) as error:
            if not alone:
                raise
            raise self._started_again(by, to, error) from None
        self.check_the_stop()
        switch()
        address = address_of(hosting, to)
        if by_is_gone:
            self.steps.pace.until(lambda: self._outlives_its_application(by), SETTLE_SECONDS)
            self.steps.pace.until(lambda: address.ask(self.steps.outbound), ALONE_SECONDS)
            return
        self._stop(by)
        try:
            self.steps.pace.until(lambda: address.ask(self.steps.outbound), ALONE_SECONDS)
        except CouldntCheck as error:
            raise self._started_again(by, to, error) from None
        if hosting.app_domains(by):
            log("the domains are taken from an application", app=self.move.app, by=by)
            hosting.serve_at(by, (), instead_of=to)

    def _have_serve(self, to: str, by: str, seconds: int, asks: bool) -> None:
        """Has `to` run with the domains that `by` may still hold. When it `asks`, each address has
        to answer within `seconds`."""
        self.bring_up(to)
        self._give_domains(to, by)
        self.bring_up(to, serving=True)
        if asks:
            address = address_of(self.steps.landlord.hosting, to)
            self.steps.pace.until(lambda: address.ask(self.steps.outbound), seconds)

    def _give_domains(self, to: str, by: str) -> None:
        hosting, domains = self.steps.landlord.hosting, self.move.domains
        if set(hosting.app_domains(to)) != set(domains):
            self.check_the_stop()
            log("the domains are given to an application", app=self.move.app, to=to)
            hosting.serve_at(to, domains, instead_of=by)

    def _started_again(self, by: str, to: str, error: Exception) -> HeldUp:
        """Has `by` serve again, since `to` doesn't alone, for the reason `error`; how the run ends.
        An earlier run may have taken the domains of `by` already."""
        self._give_domains(by, to)
        self.bring_up(by, serving=True)
        return HeldUp(
            f"with the other application stopped, {error}; so that one is started again, and serves"
        )

    def bring_up(self, uuid: str, *, serving: bool = False) -> None:
        """Has the application `uuid` run at the commit, healthy and alone; and with the proxy's
        labels for each of the app's domains when it's `serving`. One that does isn't touched."""
        self.steps.wait_for_deployments_of(uuid)
        if self._why_not_up(uuid, serving) is None:
            return
        self.check_the_stop()
        commit, hosting = self.move.commit, self.steps.landlord.hosting
        log("an application is started", app=self.move.app, uuid=uuid, commit=commit)
        if uuid == self.move.old:
            hosting.deploy(uuid, commit)
        else:
            own = self.move.own(uuid)
            if check_its_name(hosting, own) != own.image(commit):
                name_it(hosting, own, commit)
            hosting.start(uuid)
        self.steps.wait_for_deployments_of(uuid)
        self.steps.pace.until(lambda: self._why_not_up(uuid, serving), SETTLE_SECONDS)

    def _why_not_up(self, uuid: str, serving: bool) -> str | None:
        docker, (_, hosting) = self.steps.docker, self._place
        running = [each for each in containers_of(docker, uuid) if each.running]
        if len(running) != 1:
            return f"the application {uuid} has {len(running)} running containers, not one"
        stood = docker.stood(running[0].id)
        if stood is None or stood.health != HEALTHY:
            return f"the container of the application {uuid} isn't healthy"
        container = stood.container
        if commit_in(container.image) != self.move.commit:
            return f"the application {uuid} doesn't run the move's commit"
        if uuid == self.move.new:
            built = self.move.own(uuid).image(self.move.commit)
            if container.image_id != self.steps.landlord.launches.docker.image_id(built):
                return f"the application {uuid} doesn't run the image that was built"
        if set(container.networks) != {hosting.apps_network}:
            return f"the application {uuid} isn't on the client's network for its apps alone"
        if serving and not set(hosts_of(self.move.domains)) <= names_in(container.labels):
            return f"the container of the application {uuid} doesn't serve the app's domains"
        return None

    def _stop(self, uuid: str) -> None:
        """Stops the application `uuid`, and waits until nothing of it runs. Its images stay, and so
        does the application."""
        self.steps.wait_for_deployments_of(uuid)
        if self._still_runs(uuid) is None:
            return
        self.check_the_stop()
        log("an application is stopped, and kept", app=self.move.app, uuid=uuid)
        self.write(stopping=uuid)
        self.steps.landlord.hosting.stop(uuid)
        self.steps.pace.until(lambda: self._still_runs(uuid), SETTLE_SECONDS)
        self.write(stopping=None)

    def _stop_for_a_change(self, uuid: str, *, serves: str) -> None:
        """Stops `uuid`, if an earlier run started it, before what it runs with is changed: a
        container keeps what it was started with. The application `serves` has to be serving."""
        if self._still_runs(uuid) is None:
            return
        if why := self._why_not_up(serves, serving=True):
            raise CouldntCheck(f"{why}, and {uuid} has to be stopped to take over what changed")
        self._stop(uuid)

    def with_its_stop_ended(self) -> BuildMove:
        """The move, once a stop that an earlier run asked for, and didn't see done, has ended: what
        a run does first, so that the stop never takes away what this run starts."""
        uuid = self.move.stopping
        if uuid is None:
            return self.move
        try:
            self.steps.pace.until(lambda: self._still_runs(uuid), SETTLE_SECONDS)
        except CouldntCheck as error:
            # Not swallowed: the stop never reached the hosting, or it would be done by now.
            log("an earlier stop was never done", app=self.move.app, uuid=uuid, why=str(error))
        return self.write(stopping=None)

    def _still_runs(self, uuid: str) -> str | None:
        runs = any(each.running for each in containers_of(self.steps.docker, uuid))
        return f"the application {uuid} still runs" if runs else None

    def _outlives_its_application(self, uuid: str) -> str | None:
        if self._still_runs(uuid) is None:
            return None
        return (
            f"the hosting doesn't have the application {uuid} any more, and it still runs: remove"
            " its container on the server"
        )
