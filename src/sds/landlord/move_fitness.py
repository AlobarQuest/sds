"""What of an app and its databases SDS doesn't move, as they run and as the hosting is set to run
them (`move_checks`). Each function gives the reasons it finds, none when there's none, and raises
`VendorFailed` when it can't tell. No reason holds a setting's value (rule 23).

An app is moved by a new container that starts while the old one still runs, and the landlord puts
that on the client's network (`hold_moves`). So nothing may tie the app to one container or to the
hosting's shared network, and nothing else on that network may use its databases, or be used by it:
what's on it can't reach the client's.
"""

import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from ipaddress import IPv4Address
from typing import Final

from sds.landlord.approval_file import Approval
from sds.landlord.clients import Client
from sds.landlord.database_hosts import database_hosts
from sds.landlord.docker_moving import HEALTHY, MovingDocker, Stood
from sds.landlord.named_in_settings import naming_private, naming_public, naming_server
from sds.landlord.own_address import hosts_of
from sds.landlord.setups import Limits
from sds.landlord.source_database import connected_to
from sds.landlord.vendors import Hosting, VendorFailed

COMPOSE_SERVICE: Final = "com.docker.compose.service"
# Docker names each container by the first characters of its id too.
SHORT_ID: Final = 12
# The label of each container that the proxy serves.
SERVES: Final = "traefik.enable"
# Where the proxy's labels give the public names a container serves.
SERVED: Final = re.compile(r"Host\(([^)]*)\)")
A_NAME: Final = re.compile(r"[`\"']([^`\"']+)[`\"']")


@dataclass(frozen=True)
class Neighbours:
    """What else runs on the hosting's shared network."""

    on_it: tuple[Stood, ...]

    def names(self) -> frozenset[str]:
        return frozenset(name for each in self.on_it for name in each.names)


def served_names(docker: MovingDocker) -> frozenset[str]:
    """Every public name that the proxy's labels give, on any container of the server's."""
    return frozenset(name for each in docker.containers(SERVES) for name in names_in(each.labels))


def names_in(labels: Mapping[str, str]) -> frozenset[str]:
    """Every public name that a container's `labels` have the proxy serve it at."""
    return frozenset(
        name.lower()
        for value in labels.values()
        for hosts in SERVED.findall(value)
        for name in A_NAME.findall(hosts)
    )


def neighbours(docker: MovingDocker, network: str, ours: Collection[str]) -> Neighbours:
    """Each container on `network` but those with an id in `ours`."""
    found = []
    for container in docker.members(network):
        if container in ours:
            continue
        stood = docker.stood(container)
        if stood is None:
            raise VendorFailed("a container on the shared network went while it was read")
        found.append(stood)
    return Neighbours(tuple(found))


def apps_setup(
    hosting: Hosting, app: str, stood: Stood, *, keeps_host_entries: bool = False
) -> Iterator[str]:
    """What of the app can't be moved as it is. Its host entries are among that, unless the move
    keeps them."""
    setup = hosting.app_setup(app)
    yield from _limits("the app", setup.limits, stood)
    if setup.health is None:
        yield "the app's health check is off"
    elif stood.health != HEALTHY:
        yield "the app isn't healthy now"
    publishes = setup.publishes_a_port or stood.publishes_a_port
    loses_entries = setup.has_host_entries and not keeps_host_entries
    found = {
        "the app has previews on": setup.has_previews,
        "the app's container has a fixed name": setup.has_a_fixed_name,
        "the app's container has a fixed address": setup.has_a_fixed_address,
        "the app is given host entries of its own": loses_entries,
        "the app publishes a port of the server's": publishes,
        "the app has other names on its network": setup.has_more_names or _more_names(stood),
        "a push deploys the app": setup.deploys_on_a_push,
        "a deployment of the app is under way": hosting.deployments(app).under_way,
    }
    yield from (reason for reason, is_so in found.items() if is_so)


def databases_setup(hosting: Hosting, name: str, uuid: str, stood: Stood) -> Iterator[str]:
    setup, what = hosting.database_setup(uuid), f"the database {name}"
    yield from _limits(what, setup.limits, stood)
    if setup.is_public:
        yield f"{what} is public"
    if setup.publishes_a_port or stood.publishes_a_port:
        yield f"{what} publishes a port of the server's"
    if _more_names(stood):
        yield f"{what} has other names on its network"


def _limits(what: str, limits: Limits, stood: Stood) -> Iterator[str]:
    if not limits.are_set:
        yield f"{what} has no CPU limit or no memory limit"
    elif limits != stood.limits:
        yield f"{what} runs with other limits than the hosting gives it"


def _more_names(stood: Stood) -> bool:
    container = stood.container
    given = {container.name, container.id[:SHORT_ID], container.labels.get(COMPOSE_SERVICE, "")}
    return bool(stood.aliases - given)


def where_its_code_is(hosting: Hosting, client: Client, app: str) -> Iterator[str]:
    if client.repository_named(hosting.app_branch(app).repository) is None:
        yield "the app's repository isn't on the client's list"
    if set(hosts_of(hosting.app_domains(app))) - set(client.public_names.apps):
        yield "one of the app's domains isn't among the client's public names"


def its_settings(
    hosting: Hosting,
    approval: Approval,
    server: IPv4Address,
    public: Collection[str],
    beside: Neighbours,
) -> Iterator[str]:
    """What the app's settings name that it couldn't reach once it has moved, this `server`'s own
    address and `public` names among it."""
    variables = hosting.app_variables(approval.app.uuid)
    if variables.hidden:
        yield f"settings whose value the hosting hides: {_said(sorted(variables.hidden))}"
    values = variables.settings.values
    if named := naming_public(values, public):
        yield f"settings that name this server's own public names: {_said(named)}"
    if named := naming_server(values, server):
        yield f"settings that name this server's own address: {_said(named)}"
    databases = {each.uuid for each in approval.databases}
    if named := naming_private(values, beside.names() - databases):
        yield f"settings that name a private service it couldn't reach: {_said(named)}"
    hosts = database_hosts(variables)
    if hosts.unread:
        yield f"settings whose database couldn't be told: {_said(hosts.unread)}"
    # A host with no dot in it is a container's name, one that isn't running now among them.
    others = [
        setting
        for host, settings in hosts.named.items()
        if "." not in host and host not in databases
        for setting in settings
    ]
    if others:
        yield f"settings that name a database the approval doesn't: {_said(sorted(others))}"


def _said(settings: Sequence[str]) -> str:
    return ", ".join(settings)


def who_else_uses(
    docker: MovingDocker,
    networks: Sequence[str],
    app: str,
    databases: Mapping[str, str],
    beside: Neighbours,
) -> Iterator[str]:
    """What but the app, by its container's id `app`, uses one of `databases`, each uuid by its
    name, on the `networks` they're on."""
    members = [item for network in networks for item in docker.members(network).items()]
    own = {address for container, address in members if container == app and address is not None}
    if not own:
        raise VendorFailed("Docker doesn't give the app's address beside its databases")
    known = {address: container for container, address in members}
    names = {each.container.id: each.container.name for each in beside.on_it}
    for name, uuid in databases.items():
        for address in sorted(connected_to(docker, uuid) - own):
            who = names.get(known.get(address, ""), "an address that no container beside it has")
            yield f"the database {name} has another user connected: {who}"
        for each in beside.on_it:
            if each.is_told(uuid):
                yield f"the database {name} is in the settings of {each.container.name}"
