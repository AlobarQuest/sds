"""Each client's public names, which the proxy serves, and the host entries a member's app gets, so
it reaches its client's apps through the proxy (gap 8): each name resolves to the server's own
address, which D-161's rule refuses from the client range, so an app the landlord creates is given
one entry for each name it calls, at the proxy's address on its network (D-155).

Which names, by the setting `SDS_LANDLORD_CLIENT_NAMES` (`read_client_names`), one JSON object:
for each client by its name, `change_manager`, its Change Manager's names, and `apps`, its members'
apps'. Every name is a public host, and none is given twice in the whole setting, so no name stands
for two hosts. The setting has no place for an instance or the landlord, since neither has a public
name: each is called by its container's name on a private network (`private_hosts`).

An app the landlord creates may be served at its client's `apps` names alone, and a Change Manager
at its client's `change_manager` names alone, so neither can take a name that belongs to an
instance, the landlord, or another client (rule 18). An app gets its client's `apps` names as
entries, never a Change Manager's or another client's (rule 19, D-155). A Change Manager gets the
names of `SDS_LANDLORD_SERVED_HERE`, the public ones this server's proxy serves that SDS's own
containers call, such as the login service's: without an entry, the firewall refuses that call when
the name resolves to this server. Its instance it calls by the name Docker gives.

The address is the proxy's fixed one on the network (`proxy_networks`), worked out from the subnet
Docker gives at each create, never taken from an ask (rule 30): a network Docker doesn't give is
`VendorFailed`, so the create is couldn't check and makes nothing.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_replies import RESOURCE_NAME
from sds.identity_and_secrets.outbound import HOST
from sds.landlord.proxy_networks import proxys_address
from sds.landlord.vendors import Docker, HostEntry

SERVED_KINDS = frozenset({"change_manager", "apps"})


@dataclass(frozen=True)
class ClientHosts:
    """The public names of one client's Change Manager and of its members' apps."""

    change_manager: tuple[str, ...] = ()
    apps: tuple[str, ...] = ()


@dataclass(frozen=True)
class ClientNames:
    clients: Mapping[str, ClientHosts] = field(default_factory=dict)

    def of(self, client: str) -> ClientHosts:
        """`client`'s names: none when the setting doesn't give it."""
        return self.clients.get(client, ClientHosts())


def read_client_names(given: str) -> ClientNames | None:
    """The setting's names, or None when it isn't of its shape or gives a name twice."""
    clients = object_from(given)
    if clients is None:
        return None
    read = {name: _client_hosts(hosts) for name, hosts in clients.items()}
    if any(RESOURCE_NAME.fullmatch(name) is None or read[name] is None for name in read):
        return None
    hosts = {name: each for name, each in read.items() if each is not None}
    names = [name for each in hosts.values() for name in (*each.change_manager, *each.apps)]
    if len(names) != len(set(names)):
        return None
    return ClientNames(hosts)


def _client_hosts(given: object) -> ClientHosts | None:
    if not isinstance(given, dict) or set(given) != SERVED_KINDS:
        return None
    change_manager, apps = given["change_manager"], given["apps"]
    if not isinstance(change_manager, list) or not isinstance(apps, list):
        return None
    if not all(_is_a_host(name) for name in (*change_manager, *apps)):
        return None
    return ClientHosts(tuple(change_manager), tuple(apps))


def _is_a_host(given: object) -> bool:
    return isinstance(given, str) and HOST.fullmatch(given) is not None


def host_entries(docker: Docker, names: tuple[str, ...], network: str) -> tuple[HostEntry, ...]:
    """One entry for each of `names`, at the proxy's fixed address on `network`, or `VendorFailed`;
    none, and nothing read, when there's no name."""
    if not names:
        return ()
    address = proxys_address(docker.subnet_of(network))
    return tuple(HostEntry(name, address) for name in names)
