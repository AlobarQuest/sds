"""The shared proxy's place on each client's two networks (D-155): one fixed address on each, which
a client's containers' host entries name (`client_names`).

The address is the last a container can have in the network's subnet. Docker gives a container that
asks for none an address from the subnet's lower half alone (`others_range`), so none ever takes
the proxy's. A proxy that's replaced, as when Coolify restarts it, comes back on none of these
networks, or at an address Docker picked; `hold_everywhere`, on the landlord's schedule, puts it
back at its own within `HOLD_EVERY_S` seconds. The networks are the ones the landlord's list gives,
never an ask's (rule 18).
"""

from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from typing import Final

from sds.landlord.clients import read_clients
from sds.landlord.logs import log
from sds.landlord.schedule import why
from sds.landlord.vendors import Docker, VendorFailed

HOLD_EVERY_S: Final = 30.0


def proxys_address(subnet: IPv4Network) -> IPv4Address:
    return subnet.broadcast_address - 1


def others_range(subnet: IPv4Network) -> IPv4Network:
    """The part of `subnet` that Docker gives every other container an address from."""
    return next(subnet.subnets())


def hold(docker: Docker, proxy: str, network: str) -> bool:
    """Puts the container `proxy` on `network` at its fixed address, unless it's there; whether it
    did. One that isn't running has no address to look at, so it raises `VendorFailed`."""
    found = docker.inspect(proxy)
    if found is None or not found.running:
        raise VendorFailed("the proxy isn't running")
    address = proxys_address(docker.subnet_of(network))
    if docker.address_on(proxy, network) == address:
        return False
    if network in found.networks:
        docker.disconnect(proxy, network)
    try:
        docker.connect(proxy, network, address)
    except VendorFailed:
        # The kit and the landlord can both be putting it back: there already is what was wanted.
        if docker.address_on(proxy, network) != address:
            raise
    return True


def hold_everywhere(docker: Docker, proxy: str, clients: Path) -> None:
    """Holds the proxy's address on both networks of each client on the list at `clients`. One
    network that can't be done is logged, and the rest go on."""
    listed = read_clients(clients).values()
    for network in [each for one in listed if one.hosting for each in one.hosting.networks()]:
        try:
            if hold(docker, proxy, network):
                log("the proxy is put at its address", name=network)
        except VendorFailed as error:
            # Not swallowed: logged by the network's name, and the next pass tries it again.
            log("the proxy couldn't be put at its address", name=network, **why(error))
