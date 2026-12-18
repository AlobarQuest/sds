"""A launch's network of its own, cut from the reserved client range (D-161), and the check that the
server refuses it before it's used.

One standing firewall rule on the server refuses new connections from the reserved range to the
server's own addresses. The landlord runs in a container and can't read the host's rules, so it
checks the rule by what it does: a probe container on the new network tries the server's address
and a port, both settings. A connection that succeeds means the rule is missing. A refusal or a
time out is the rule's only when the same probe, run on Docker's own network outside the range
(`CONTROL_NETWORK`), connects: otherwise nothing answers on that port, or the server can't be
reached at all, and a refusal proves nothing. So the rule is in place only when the probe from the
new network is refused and the control connects. Anything else couldn't check: the network is
removed and the start answers couldn't check, with the reason logged. A network is never used
unprobed.
"""

from collections.abc import Mapping
from datetime import timedelta
from ipaddress import IPv4Network, ip_network
from typing import Final

from sds.landlord.launches import EXPIRES_LABEL, KIND_PROBE, LABEL, Launches
from sds.landlord.vendors import NewContainer, VendorFailed

SUBNET_PREFIX: Final = 28
PROBE_SECONDS: Final = 5
# The probe's own time limit: Docker's wait gives up after it, and the reaper removes a probe left
# behind after its expiry.
PROBE_LIMIT: Final = timedelta(seconds=60)
PROBE_CPU_MILLICORES: Final = 250
PROBE_MEMORY_MIB: Final = 64
REFUSED: Final = 40
CONNECTED: Final = 41
# What a probe's name is, before its launch's: one on the launch's network, and its control.
PROBE_PREFIX: Final = "probe-"
CONTROL_PREFIX: Final = "control-"
# Docker's own bridge network, outside the reserved range, where the control probe runs.
CONTROL_NETWORK: Final = "bridge"
# Exits `REFUSED` when the server refuses or doesn't answer, and `CONNECTED` when it connects. Any
# other exit, such as Python's own for an error, couldn't check.
PROBE: Final = f"""
import errno, socket, sys
try:
    socket.create_connection((sys.argv[1], int(sys.argv[2])), timeout=float(sys.argv[3])).close()
except (ConnectionRefusedError, TimeoutError):
    sys.exit({REFUSED})
except OSError as error:
    if error.errno in (errno.EHOSTUNREACH, errno.ENETUNREACH, errno.EACCES):
        sys.exit({REFUSED})
    raise
sys.exit({CONNECTED})
"""


def open_network(launches: Launches, name: str, labels: Mapping[str, str]) -> str | None:
    """Creates the network `name` from the reserved range and probes it; None when the server
    refuses it, or the reason it's removed again."""
    with launches.networks_lock:
        subnet = free_subnet(launches.settings.reserved, launches.docker.subnets())
        if subnet is None:
            return "the reserved range has no subnet free"
        launches.docker.create_network(name, subnet, labels)
    reason = probe(launches, name)
    if reason is not None:
        launches.docker.remove_network(name)
    return reason


def free_subnet(reserved: IPv4Network, in_use: frozenset[str]) -> str | None:
    """The first subnet of `SUBNET_PREFIX` in `reserved` that overlaps none in use."""
    used = [ip_network(each, strict=False) for each in in_use]
    for subnet in reserved.subnets(new_prefix=SUBNET_PREFIX):
        if not any(subnet.overlaps(each) for each in used):
            return str(subnet)
    return None


def probe(launches: Launches, network: str) -> str | None:
    """None when the server refuses the probe from `network` and answers it from outside the
    range, or why the network can't be used."""
    code = _probed(launches, PROBE_PREFIX + network, network)
    if isinstance(code, str):
        return code
    if code == CONNECTED:
        return (
            "the server's address is reachable from a client network: the firewall rule is missing"
        )
    if code != REFUSED:
        return f"the firewall's probe couldn't check: it exited {code}"
    control = _probed(launches, CONTROL_PREFIX + network, CONTROL_NETWORK)
    if isinstance(control, str):
        return control
    if control != CONNECTED:
        return (
            "the firewall's probe couldn't check: the server's port doesn't answer from outside"
            f" the reserved range either (exit {control}), so its refusal proves nothing"
        )
    return None


def _probed(launches: Launches, name: str, network: str) -> int | str:
    """The probe's exit code, run as `name` on `network`, or why it couldn't run."""
    settings, docker = launches.settings, launches.docker
    expiry = launches.now() + PROBE_LIMIT
    command = ("python3", "-c", PROBE, str(settings.server), str(settings.probe_port))
    new = NewContainer(
        image=settings.probe_image,
        command=(*command, str(PROBE_SECONDS)),
        labels={LABEL: KIND_PROBE, EXPIRES_LABEL: expiry.isoformat()},
        network=network,
        cpu_millicores=PROBE_CPU_MILLICORES,
        memory_mib=PROBE_MEMORY_MIB,
        folder="/",
    )
    try:
        docker.ensure_image(settings.probe_image)
        docker.create_container(name, new)
        docker.start(name)
        return docker.wait(name, PROBE_LIMIT.total_seconds())
    except VendorFailed as error:
        return f"the firewall's probe couldn't run: {error}"
    finally:
        docker.remove_container(name)
