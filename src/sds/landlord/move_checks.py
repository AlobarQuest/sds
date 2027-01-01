"""What a takeover's move checks before it changes anything (`move_app`). It refuses, giving every
reason it finds at once, and a check that can't tell is a reason too (`MoveRefused`).

- What the client approved: the list kept passed whole, each database's backup among it; it's the
  one whose fingerprint was approved; and a list made now is the same.
- Whose it all is: the landlord's list is good; no client holds the app or a database; the names
  approved are free; no other move names any of it, none is under way, and no move's record is
  damaged; the app's repository and domains are the client's own; and the client's share has room.
- How it runs (`move_fitness`): one container that the landlord can hold, on one shared network, at
  one full commit that's on the app's branch, answering at its own address.
"""

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord_launch import CPU_KEY, MEMORY_KEY
from sds.identity_and_secrets.outbound import Outbound
from sds.landlord.app_standing import commit_in, containers_of
from sds.landlord.approval_file import Approval
from sds.landlord.asks import Landlord
from sds.landlord.build_moves import held_apps
from sds.landlord.clients import Client, ListError
from sds.landlord.coolify_replies import NETWORK
from sds.landlord.create_asks import is_taken
from sds.landlord.created import APP, DATABASE, UUID, read_records
from sds.landlord.docker_moving import MovingDocker, Stood
from sds.landlord.held_twice import holders_of
from sds.landlord.hold_moves import is_held_as
from sds.landlord.journal import CLIENT, JournalError
from sds.landlord.move_fitness import (
    apps_setup,
    databases_setup,
    its_settings,
    neighbours,
    served_names,
    where_its_code_is,
    who_else_uses,
)
from sds.landlord.move_records import Before
from sds.landlord.moves import Move, Moves, Resource, State, is_a_sha256
from sds.landlord.own_address import OwnAddress, own_address
from sds.landlord.setups import Limits
from sds.landlord.share import is_over_share
from sds.landlord.take_over_list import fingerprint_of_list, take_over_list
from sds.landlord.take_over_refusals import Standing, TakeOverRefused, standing_here
from sds.landlord.vendors import Hosting, VendorFailed

RESTING: Final = frozenset({State.MOVED, State.PUT_BACK})


class MoveRefused(Exception):
    """The move doesn't start. `reasons` gives each one."""

    def __init__(self, *reasons: str) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = reasons


@dataclass(frozen=True)
class Ready:
    """What the checks found, which the move goes by: the app's container, the commit it runs, the
    shared network it leaves for the client's own, each resource's limits by its uuid, what a
    put-back needs, and the limits of each approved name that this move has recorded as created
    already."""

    container: str
    commit: str
    leaves: str
    apps_network: str
    limits: Mapping[str, Limits]
    before: Before
    recorded: Mapping[str, Limits]


@dataclass
class Reasons:
    """The reasons found so far, in order, and whether any is of a check that could tell."""

    found: list[str] = field(default_factory=list)
    refuses: bool = False

    def about(self, what: str, check: Callable[[], Iterable[str]]) -> None:
        """Adds each reason `check` gives, or that it couldn't tell."""
        try:
            for each in check():
                self.found.append(each)
                self.refuses = True
        except TakeOverRefused as error:
            # Not swallowed: it's a reason of its own.
            self.found.append(str(error))
            self.refuses = True
        except (VendorFailed, ListError, JournalError) as error:
            # Not swallowed: a check that can't tell refuses.
            self.found.append(f"{what} couldn't be checked: {error}")

    def stop_here(self) -> None:
        """Refuses when there's a reason so far: what's checked next goes by what's before it."""
        if self.found:
            raise MoveRefused(*self.found)


@dataclass(frozen=True)
class MoveChecks:
    landlord: Landlord
    docker: MovingDocker
    outbound: Outbound

    def ready(self, approval: Approval, moves: Moves) -> Ready:
        """What the move goes by, or `MoveRefused`. Nothing here changes anything."""
        reasons, prepared = Reasons(), prepared_before(moves, approval)
        recorded: dict[str, Limits] = {}
        reasons.about("the kept list", lambda: self._kept(approval))
        reasons.about("the moves", lambda: _other_moves(approval, moves))
        reasons.about("who holds what", lambda: self._held(approval, prepared, recorded))
        reasons.stop_here()
        client, standing = self._found(approval)
        reasons.about("the list", lambda: self._fresh(approval, standing))
        reasons.about("its networks", lambda: self._networks(approval, client, standing))
        stood: dict[str, Stood] = {}
        reasons.about("its containers", lambda: self._containers(approval, standing, stood))
        reasons.stop_here()
        app = approval.app.uuid
        commit = commit_in(stood[app].container.image)
        limits = {uuid: each.limits for uuid, each in stood.items()}
        self._how_it_runs(reasons, approval, client, stood, prepared)
        reasons.about("the share", lambda: self._share(approval.client, client, limits, recorded))
        reasons.about("its own address", lambda: self._answers(app))
        reasons.stop_here()
        if commit is None or client.hosting is None:
            raise MoveRefused("the app has no commit, or its client no network")
        [leaves] = stood[app].container.networks
        containers = {s.container.id: s.container.networks for s in stood.values()}
        return Ready(
            container=stood[app].container.id,
            commit=commit,
            leaves=leaves,
            apps_network=client.hosting.apps_network,
            limits=limits,
            before=Before(self._pin(app), containers, limits),
            recorded=recorded,
        )

    def still_ready(self, approval: Approval, moving: Move) -> None:
        """`MoveRefused` unless all is as it was approved, right before a deployment: the move may
        have rested for days, with each database on the client's network too."""
        reasons = Reasons()
        client, standing = self._found(approval)
        ours = moving.apps_network
        reasons.about("the list", lambda: self._fresh(approval, standing, besides=ours))
        stood: dict[str, Stood] = {}
        reasons.about("its containers", lambda: self._containers(approval, standing, stood))
        reasons.stop_here()
        self._how_it_runs(reasons, approval, client, stood, moving)
        reasons.about("its limits", lambda: _other_limits(moving, stood))
        reasons.stop_here()

    def others_connected(self, moving: Move) -> str | None:
        """Who but the app, which is on the client's network by now, still uses one of its databases
        and would be cut off once it has moved; None for nobody."""
        running = [each for each in containers_of(self.docker, moving.app) if each.running]
        if len(running) != 1:
            return f"the app has {len(running)} running containers, and should have one"
        [app] = running
        databases = {
            each["name"]: each["uuid"]
            for each in moving.record["resources"]
            if each["kind"] == DATABASE
        }
        shared, ours = moving.resources[0].leaves, moving.apps_network
        found = map(self.docker.inspect, databases.values())
        its_own = {app.id, *(each.id for each in found if each is not None)}
        beside = neighbours(self.docker, shared, its_own)
        users = who_else_uses(self.docker, [shared, ours], app.id, databases, beside)
        return "; ".join(users) or None

    def _how_it_runs(
        self,
        reasons: Reasons,
        approval: Approval,
        client: Client,
        stood: Mapping[str, Stood],
        begun: Move | None,
    ) -> None:
        app, hosting = approval.app.uuid, self.landlord.hosting
        commit = commit_in(stood[app].container.image)
        for each in approval.databases:
            reasons.about(
                f"how the database {each.name} is set",
                lambda it=each: databases_setup(hosting, it.name, it.uuid, stood[it.uuid]),
            )
        reasons.about("how the app is set", lambda: apps_setup(hosting, app, stood[app]))
        reasons.about("whose its code is", lambda: where_its_code_is(hosting, client, app))
        reasons.about("its commit", lambda: self._commit(client, app, commit, begun))
        reasons.about("what runs beside it", lambda: self._beside(approval, stood))

    def _found(self, approval: Approval) -> tuple[Client, Standing]:
        """The client, and what of the app and its databases runs here."""
        try:
            client = self.landlord.clients.read()[approval.client]
            return client, standing_here(self.landlord, self.docker, approval.asked)
        except TakeOverRefused as error:
            raise MoveRefused(str(error)) from None
        except (ListError, JournalError, VendorFailed) as error:
            raise MoveRefused(f"where it runs couldn't be checked: {error}") from None

    def _pin(self, app: str) -> str:
        try:
            return self.landlord.hosting.app_setup(app).pin
        except VendorFailed as error:
            raise MoveRefused(f"the commit it's set to couldn't be checked: {error}") from None

    def _answers(self, app: str) -> Iterable[str]:
        address_of(self.landlord.hosting, app).ask(self.outbound)
        return ()

    def _kept(self, approval: Approval) -> Iterator[str]:
        kept = self.landlord.launches.journal.read_take_over(approval.client, approval.app.uuid)
        if kept is None:
            yield "no list is kept for the app"
            return
        if kept.get("answer") != Answer.PASSED.value:
            yield "the list kept didn't pass whole"
        content = kept.get("list")
        found = fingerprint_of_list(content) if isinstance(content, dict) else None
        if [found, kept.get("fingerprint")] != [approval.list_fingerprint] * 2:
            yield "the list kept isn't the one approved"
        proofs = _by_database(kept.get("proofs"))
        for each in approval.databases:
            if proofs.get(each.uuid) != Answer.PASSED.value:
                yield f"no backup of the database {each.name} is proven good"

    def _fresh(self, approval: Approval, standing: Standing, besides: str = "") -> Iterator[str]:
        """Whether a list made now is the approved one, but for the network `besides`, which the
        move itself put the databases on."""
        listed = take_over_list(self.landlord, self.docker, approval.asked, standing)
        for each in listed.content["databases"]:
            each["networks"] = [network for network in each["networks"] if network != besides]
        yield from (f"a part of the list couldn't be read: {each}" for each in listed.unread)
        if listed.fingerprint != approval.list_fingerprint:
            yield "what runs now isn't what the approved list says"

    def _held(
        self, approval: Approval, prepared: Move | None, recorded: dict[str, Limits]
    ) -> Iterator[str]:
        """Who holds what's approved. What this move recorded as created before it was stopped is
        its own, and goes in `recorded`."""
        clients = self.landlord.clients
        in_place = clients.in_place()
        if in_place.answer is not Answer.PASSED:
            yield f"the landlord's list can't say who holds what: {in_place.reason}"
            return
        listed = clients.read()
        if approval.client not in listed:
            yield "the landlord's list doesn't name the client"
            return
        created = read_records(self.landlord.launches.journal).for_everyone()
        also = held_apps(self.landlord.launches.journal)
        for each in approval.each:
            record = created.get(each.name, {})
            ours = (record.get(CLIENT), record.get(UUID)) == (approval.client, each.uuid)
            holders = holders_of(each.uuid, listed, created, also)
            if ours and prepared is not None:
                recorded[each.name] = Limits(record[CPU_KEY], record[MEMORY_KEY])
            elif holders - {approval.client}:
                yield f"{each.name} is another client's"
            elif holders:
                yield f"{each.name} is on this client's list already"
            elif is_taken(self.landlord, each.name):
                yield f"the name {each.name} is taken"

    def _networks(self, approval: Approval, client: Client, standing: Standing) -> Iterator[str]:
        listed = self.landlord.clients.read().values()
        clients_own = {
            each for one in listed if one.hosting is not None for each in one.hosting.networks()
        }
        shared = {network for each in standing.app for network in each.networks}
        if len(shared) != 1 or shared != set(standing.networks):
            yield "the app isn't on one shared network alone"
        elif shared & clients_own or not all(map(NETWORK.fullmatch, shared)):
            yield "the app isn't on a network the hosting shares"
        for each in approval.databases:
            if set(standing.databases[each.uuid].networks) != shared:
                yield f"the database {each.name} isn't on the app's shared network alone"
        if client.hosting is None:
            yield "the landlord's list gives the client no network"
        else:
            self.landlord.launches.docker.subnet_of(client.hosting.apps_network)

    def _containers(
        self, approval: Approval, standing: Standing, stood: dict[str, Stood]
    ) -> Iterator[str]:
        """Reads each container into `stood`, by its resource's uuid."""
        if len(standing.app) != 1:
            yield f"the app has {len(standing.app)} running containers, and should have one"
            return
        found = {approval.app.uuid: standing.app[0], **standing.databases}
        for each in approval.each:
            kind = APP if each is approval.app else DATABASE
            container = found[each.uuid]
            held = is_held_as(container, Resource(kind, each.uuid, ""))
            if not held or not is_a_sha256(container.id):
                yield f"{each.name} has to be deployed again, so that its container names it"
                continue
            read = self.docker.stood(container.id)
            if read is None:
                raise VendorFailed(f"the container of {each.name} went while it was read")
            stood[each.uuid] = read

    def _commit(
        self, client: Client, app: str, commit: str | None, begun: Move | None
    ) -> Iterator[str]:
        if commit is None:
            yield "the app's image doesn't say the one full commit it runs"
            return
        if begun is not None and begun.record["commit"] != commit:
            yield "the app runs another commit than when the move began: put it back first"
        deployed_from = self.landlord.hosting.app_branch(app)
        repository = client.repository_named(deployed_from.repository)
        code = self.landlord.launches.code
        # With no repository on the client's list, the check of whose the code is refuses it.
        if repository is not None and not code.is_on_branch(
            repository, deployed_from.branch, commit
        ):
            yield "the commit the app runs isn't on its branch"

    def _beside(self, approval: Approval, stood: Mapping[str, Stood]) -> Iterator[str]:
        app = stood[approval.app.uuid].container
        [network] = app.networks
        ours = {each.container.id for each in stood.values()}
        beside = neighbours(self.docker, network, ours)
        hosting, server = self.landlord.hosting, self.landlord.launches.settings.server
        yield from its_settings(hosting, approval, server, self._public_names(), beside)
        databases = {each.name: each.uuid for each in approval.databases}
        yield from who_else_uses(self.docker, [network], app.id, databases, beside)

    def _public_names(self) -> set[str]:
        """Each public name this server serves, by the landlord's list and settings, and the
        labels its proxy goes by."""
        listed = {
            name
            for each in self.landlord.clients.read().values()
            for name in (*each.public_names.change_manager, *each.public_names.apps)
        }
        return listed | set(self.landlord.served_here) | served_names(self.docker)

    def _share(
        self,
        name: str,
        client: Client,
        limits: Mapping[str, Limits],
        recorded: Mapping[str, Limits],
    ) -> Iterator[str]:
        # One recorded already counts by its record, which this move writes again.
        cpu = sum(each.cpu_millicores for each in limits.values())
        memory = sum(each.memory_mib for each in limits.values())
        cpu -= sum(each.cpu_millicores for each in recorded.values())
        memory -= sum(each.memory_mib for each in recorded.values())
        if is_over_share(self.landlord.launches, name, client, cpu, memory):
            yield "the app and its databases take more than the client's share has left"


def address_of(hosting: Hosting, app: str) -> OwnAddress:
    """Where the app is asked, or `VendorFailed` when it can't be told."""
    health = hosting.app_setup(app).health
    if health is None:
        raise VendorFailed("the app's health check is off")
    return own_address(hosting.app_domains(app), health)


def move_of(moves: Moves, client: str, app: str) -> Move | None:
    return next((each for each in moves.whole if (each.client, each.app) == (client, app)), None)


def prepared_before(moves: Moves, approval: Approval) -> Move | None:
    """This move, when a run before this one prepared it and changed nothing yet."""
    found = move_of(moves, approval.client, approval.app.uuid)
    return found if found is not None and found.state is State.PREPARED else None


def _other_moves(approval: Approval, moves: Moves) -> Iterator[str]:
    if moves.damaged:
        yield f"a move's record is damaged: {'; '.join(moves.damaged)}"
    asked = {each.uuid for each in approval.each}
    for move in moves.whole:
        if (move.client, move.app) == (approval.client, approval.app.uuid):
            continue
        if move.state not in RESTING:
            yield f"another move is under way: {move.client}'s app {move.app}"
        elif asked & {each.uuid for each in move.resources}:
            yield f"another move names the app or a database: {move.client}'s app {move.app}"


def _by_database(proofs: Any) -> dict[str, Any]:
    """Each proof's answer, by its database's uuid."""
    given = [each for each in proofs if isinstance(each, dict)] if isinstance(proofs, list) else []
    return {str(each.get("database")): each.get("answer") for each in given}


def _other_limits(moving: Move, stood: Mapping[str, Stood]) -> Iterator[str]:
    """What runs with other limits than the move's record gives, which count in the share."""
    for each in moving.record["resources"]:
        if stood[each["uuid"]].limits != Limits(each[CPU_KEY], each[MEMORY_KEY]):
            yield f"{each['name']} has other limits than when the move began: set them back"
