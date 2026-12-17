"""The host entries a client's container gets, so it reaches the names it calls through the proxy
(gap 8): each name resolves to the server's own address, which D-161's rule refuses from the
client range, so a container the landlord creates on a client network is given one entry for each
of the landlord's client names (`SDS_LANDLORD_CLIENT_NAMES`), at the proxy's address on that
network (D-155). The address is read from Docker at each create, never taken from an ask (rule 30):
one Docker doesn't give is `VendorFailed`, so the create is couldn't check and makes nothing.
"""

from collections.abc import Sequence
from typing import Final

from sds.landlord.vendors import Docker, HostEntry, VendorFailed

# The shared proxy's container, Coolify's own name for it, which is on each client network.
PROXY: Final = "coolify-proxy"


def host_entries(docker: Docker, names: Sequence[str], network: str) -> tuple[HostEntry, ...]:
    """One entry for each of `names`, at the proxy's address on `network`, or `VendorFailed`."""
    address = docker.address_on(PROXY, network)
    if address is None:
        raise VendorFailed("Docker gives the proxy no address on the client's network")
    return tuple(HostEntry(name, address) for name in names)
