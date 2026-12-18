"""The host entries a client's container gets, so it reaches the names it calls through the proxy
(gap 8): each name resolves to the server's own address, which D-161's rule refuses from the
client range, so a container the landlord creates on a client network is given one entry for each
name it calls, at the proxy's address on that network (D-155).

Which names, by the setting `SDS_LANDLORD_CLIENT_NAMES` (`read_client_names`), one JSON object:
the landlord's own name, `landlord`, and under `clients`, for each client by its name, the names of
the hosts on each of its two networks, `instance` (its instance and its Change Manager) and `apps`
(its members' apps). A container on a client's apps network gets that client's `apps` names alone,
never the landlord's, an instance's, a Change Manager's, or another client's (rule 19, D-155). A
container on its instance network gets the landlord's name and its own client's names. A client
the setting doesn't give gets only the landlord's name, on its instance network. Every name is a
host, and none is given twice in the whole setting, so no name stands for two hosts.

The same names are the client's public domains, which the proxy serves: an app the landlord creates
may be served at its client's `apps` names alone, and a Change Manager at its client's `instance`
names alone (rule 18).

The address is read from Docker at each create, from the proxy's container (`SDS_LANDLORD_PROXY`),
never taken from an ask (rule 30): one Docker doesn't give is `VendorFailed`, so the create is
couldn't check and makes nothing.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_replies import RESOURCE_NAME
from sds.identity_and_secrets.outbound import HOST
from sds.landlord.vendors import Docker, HostEntry, VendorFailed

NETWORK_KINDS = frozenset({"instance", "apps"})


@dataclass(frozen=True)
class ClientHosts:
    """The names of the hosts on one client's instance network and on its apps network."""

    instance: tuple[str, ...] = ()
    apps: tuple[str, ...] = ()


@dataclass(frozen=True)
class ClientNames:
    landlord: str
    clients: Mapping[str, ClientHosts] = field(default_factory=dict)

    def on_apps_network(self, client: str) -> tuple[str, ...]:
        """The names a container on `client`'s apps network calls: its own members' apps."""
        return self.clients.get(client, ClientHosts()).apps

    def instance_hosts(self, client: str) -> tuple[str, ...]:
        """The names of `client`'s own hosts on its instance network: its instance's and its
        Change Manager's."""
        return self.clients.get(client, ClientHosts()).instance

    def on_instance_network(self, client: str) -> tuple[str, ...]:
        """The names a container on `client`'s instance network calls: the landlord's, and its
        own instance's, Change Manager's, and members' apps'."""
        return (self.landlord, *self.instance_hosts(client), *self.on_apps_network(client))


def read_client_names(given: str) -> ClientNames | None:
    """The setting's names, or None when it isn't of its shape or gives a name twice."""
    setting = object_from(given)
    if setting is None or set(setting) != {"landlord", "clients"}:
        return None
    landlord, clients = setting["landlord"], setting["clients"]
    if not isinstance(clients, dict) or not _is_a_host(landlord):
        return None
    read = {name: _client_hosts(hosts) for name, hosts in clients.items()}
    if any(RESOURCE_NAME.fullmatch(name) is None or read[name] is None for name in read):
        return None
    hosts = {name: each for name, each in read.items() if each is not None}
    names = [landlord, *(n for each in hosts.values() for n in (*each.instance, *each.apps))]
    if len(names) != len(set(names)):
        return None
    return ClientNames(str(landlord), hosts)


def _client_hosts(given: object) -> ClientHosts | None:
    if not isinstance(given, dict) or set(given) != NETWORK_KINDS:
        return None
    instance, apps = given["instance"], given["apps"]
    if not isinstance(instance, list) or not isinstance(apps, list):
        return None
    if not all(_is_a_host(name) for name in (*instance, *apps)):
        return None
    return ClientHosts(tuple(instance), tuple(apps))


def _is_a_host(given: object) -> bool:
    return isinstance(given, str) and HOST.fullmatch(given) is not None


def host_entries(
    docker: Docker, proxy: str, names: tuple[str, ...], network: str
) -> tuple[HostEntry, ...]:
    """One entry for each of `names`, at the address of the container `proxy` on `network`, or
    `VendorFailed`; none, and nothing read, when there's no name."""
    if not names:
        return ()
    address = docker.address_on(proxy, network)
    if address is None:
        raise VendorFailed("Docker gives the proxy no address on the client's network")
    return tuple(HostEntry(name, address) for name in names)
