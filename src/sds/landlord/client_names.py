"""The host entries a member's app gets, so it reaches its client's apps through the proxy (gap 8).
Each public name on the client's list (`clients`) resolves to the server's own address, which
D-161's rule refuses from the client range, so an app the landlord creates is given one entry for
each name it calls, at the proxy's address on its network (D-155).

An app the landlord creates may be served at its client's `apps` names alone, and a Change Manager
at its client's `change_manager` names alone, so neither can take a name that belongs to an
instance, the landlord, or another client (rule 18). An app gets its client's `apps` names as
entries, never a Change Manager's or another client's (rule 19, D-155). A Change Manager gets the
names of `SDS_LANDLORD_SERVED_HERE`, the public ones this server's proxy serves that SDS's own
containers call, such as the login service's: without an entry, the firewall refuses that call when
the name resolves to this server. Its instance it calls by the name Docker gives (`private_hosts`).

The address is the proxy's fixed one on the network (`proxy_networks`), worked out from the subnet
Docker gives at each create, never taken from an ask (rule 30): a network Docker doesn't give is
`VendorFailed`, so the create is couldn't check and makes nothing.
"""

from sds.landlord.proxy_networks import proxys_address
from sds.landlord.vendors import Docker, HostEntry


def host_entries(docker: Docker, names: tuple[str, ...], network: str) -> tuple[HostEntry, ...]:
    """One entry for each of `names`, at the proxy's fixed address on `network`, or `VendorFailed`;
    none, and nothing read, when there's no name."""
    if not names:
        return ()
    address = proxys_address(docker.subnet_of(network))
    return tuple(HostEntry(name, address) for name in names)
