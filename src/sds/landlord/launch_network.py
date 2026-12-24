"""A launch's network of its own, or a migration's build's (`migrations`), cut from the launches'
range (D-161), and the check that the server's firewall holds it before it's used.

Standing firewall rules on the server refuse a launch's new connections: to the server's own
addresses, on its own ports and the ones Docker publishes alike (D-161), and to every address that
isn't public (`NOT_PUBLIC`, D-164). The landlord runs in a container and can't read the host's
rules, so it checks them by what they do: a probe container on the new network tries three targets,
each a setting: a port of the server's own, a port Docker publishes on it, and a private address off
the server. One that connects means a rule is missing. A refusal or a time out is the rules' only
when the same probe, run on Docker's own network outside the range (`CONTROL_NETWORK`), connects to
all three: otherwise nothing answers there at all, and a refusal proves nothing. So the rules are
in place only when the probe from the new network is refused by every target and the control
connects to every one. Anything else couldn't check: the network is removed and the start answers
couldn't check, with the reason logged. A network is never used unprobed. A private address in one
range shows that range's rule alone; a link-local one shows that the firewall's script got through
every rule, since it puts that rule in last (`deploy/server/firewall.sh`).

`probe_on_schedule` does the same on a network of its own, every `PROBE_EVERY_S` seconds, so a rule
the probe tries that goes missing shows before a launch needs it. `readiness` is what the last probe found, a
start's or the schedule's, and its age; one older than `STALE_AFTER` couldn't check.
"""

from collections.abc import Mapping
from datetime import timedelta
from ipaddress import IPv4Network, ip_network
from typing import Final

from sds.checks.result import Answer, Result
from sds.landlord.launches import (
    CONTROL_PREFIX,
    EXPIRES_LABEL,
    KIND_PROBE,
    LABEL,
    PROBE_PREFIX,
    Launches,
    Probed,
    Target,
)
from sds.landlord.logs import log
from sds.landlord.vendors import Docker, NewContainer, VendorFailed

SUBNET_PREFIX: Final = 28
# Link-local addresses, where a server's metadata service is: refused to every client network.
LINK_LOCAL: Final = IPv4Network("169.254.0.0/16")
# Every private range, and the range providers share.
PRIVATE: Final = tuple(
    IPv4Network(each) for each in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")
)
# What a launch and a member's app are refused beside the server's own addresses. An app still
# reaches its own network's subnet, where its database and the proxy are.
NOT_PUBLIC: Final = (*PRIVATE, LINK_LOCAL)
CHECK: Final = "the firewall's probe"
PROBE_SECONDS: Final = 5
# The probe's own time limit: Docker's wait gives up after it, and the reaper removes a probe left
# behind after its expiry.
PROBE_LIMIT: Final = timedelta(seconds=60)
PROBE_CPU_MILLICORES: Final = 250
PROBE_MEMORY_MIB: Final = 64
# Less than the kit waits for the landlord to be ready.
PROBE_EVERY_S: Final = 240.0
STALE_AFTER: Final = timedelta(seconds=3 * PROBE_EVERY_S)
# The schedule's own network, named as a launch's is, by a fingerprint no launch gets.
SCHEDULED: Final = "launch-" + "0" * 32
# Docker's own bridge network, outside the reserved range, where the control probe runs.
CONTROL_NETWORK: Final = "bridge"
# The probe's targets, in the order it's given them.
TARGETS: Final = ("the server's own port", "a port Docker publishes", "a private address")
# The probe exits this when every target refuses it. Each target that connects adds its own bit, the
# first target's 1, the second's 2, and so on. Any other exit, such as Python's own for an error,
# couldn't check.
REFUSED: Final = 40
CONNECTED: Final = REFUSED + (1 << len(TARGETS)) - 1
PROBE: Final = f"""
import errno, socket, sys
from concurrent.futures import ThreadPoolExecutor
def connects(target):
    host, port = target.split(":")
    try:
        socket.create_connection((host, int(port)), timeout={PROBE_SECONDS}).close()
    except (ConnectionRefusedError, TimeoutError):
        return False
    except OSError as error:
        if error.errno in (errno.EHOSTUNREACH, errno.ENETUNREACH, errno.EACCES):
            return False
        raise
    return True
with ThreadPoolExecutor() as pool:
    found = list(pool.map(connects, sys.argv[1:]))
sys.exit({REFUSED} + sum(1 << number for number, each in enumerate(found) if each))
"""


def open_network(launches: Launches, name: str, labels: Mapping[str, str]) -> str | None:
    """Creates the network `name` from the launches' range and probes it, and keeps what the probe
    found; None when the firewall holds it, or the reason it's removed again."""
    with launches.networks_lock:
        subnet = free_subnet(launches.settings.launch_range, launches.docker.subnets())
        if subnet is None:
            return "the launches' range has no subnet free"
        launches.docker.create_network(name, subnet, labels)
    found = _probe(launches, name)
    launches.probed = Probed(found, launches.now())
    if found.answer is Answer.PASSED:
        return None
    launches.docker.remove_network(name)
    return found.reason


def remove_left_probes(docker: Docker, network: str) -> None:
    """Removes the probe on `network` and its control, when a stopped landlord left them."""
    for prefix in (PROBE_PREFIX, CONTROL_PREFIX):
        docker.remove_container(prefix + network)


def free_subnet(launch_range: IPv4Network, in_use: frozenset[str]) -> str | None:
    """The first subnet of `SUBNET_PREFIX` in `launch_range` that overlaps none in use."""
    used = [ip_network(each, strict=False) for each in in_use]
    for subnet in launch_range.subnets(new_prefix=SUBNET_PREFIX):
        if not any(subnet.overlaps(each) for each in used):
            return str(subnet)
    return None


def probe_on_schedule(launches: Launches) -> None:
    """Probes a network of the schedule's own, and removes it. What a stopped landlord left of the
    last one is removed first."""
    docker = launches.docker
    expiry = launches.now() + PROBE_LIMIT
    labels = {LABEL: KIND_PROBE, EXPIRES_LABEL: expiry.isoformat()}
    try:
        remove_left_probes(docker, SCHEDULED)
        docker.remove_network(SCHEDULED)
        reason = open_network(launches, SCHEDULED, labels)
        docker.remove_network(SCHEDULED)
    except VendorFailed as error:
        # Not swallowed: kept as couldn't check, so readiness says so, and logged below.
        reason = f"{CHECK} couldn't run: {error}"
        launches.probed = Probed(Result(CHECK, Answer.COULDNT_CHECK, reason), launches.now())
    log("the firewall's probe on its schedule", passed=reason is None, reason=reason or "")


def readiness(launches: Launches) -> tuple[Result, float | None]:
    """What the last probe found, and its age in seconds, or None before the first. One past
    `STALE_AFTER` couldn't check, whatever it found."""
    last = launches.probed
    if last is None:
        return Result(CHECK, Answer.COULDNT_CHECK, "it hasn't run yet"), None
    age = launches.now() - last.at
    if age > STALE_AFTER:
        old = Result(CHECK, Answer.COULDNT_CHECK, "its last result is too old")
        return old, age.total_seconds()
    return last.result, age.total_seconds()


def _probe(launches: Launches, network: str) -> Result:
    """Passed when every target refuses the probe from `network` and answers it from outside the
    range; failed when one connects from `network`."""
    found = _connected(launches, PROBE_PREFIX + network, network)
    if isinstance(found, str):
        return Result(CHECK, Answer.COULDNT_CHECK, found)
    if found:
        reached = ", ".join(found)
        reason = f"a client network reaches {reached}: a firewall rule is missing"
        return Result(CHECK, Answer.FAILED, reason)
    control = _connected(launches, CONTROL_PREFIX + network, CONTROL_NETWORK)
    if isinstance(control, str):
        return Result(CHECK, Answer.COULDNT_CHECK, control)
    silent = [each for each in TARGETS if each not in control]
    if silent:
        reason = (
            f"{CHECK} couldn't check: from outside the reserved range, there's no answer from"
            f" {', '.join(silent)} either, so a refusal proves nothing"
        )
        return Result(CHECK, Answer.COULDNT_CHECK, reason)
    return Result(CHECK, Answer.PASSED)


def _connected(launches: Launches, name: str, network: str) -> list[str] | str:
    """Which of `TARGETS` the probe, run as `name` on `network`, connects to, or why it couldn't
    check."""
    settings, docker = launches.settings, launches.docker
    targets = (
        Target(settings.server, settings.probe_port),
        Target(settings.server, settings.published_port),
        settings.private_target,
    )
    expiry = launches.now() + PROBE_LIMIT
    new = NewContainer(
        image=settings.probe_image,
        command=("python3", "-c", PROBE, *map(str, targets)),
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
        code = docker.wait(name, PROBE_LIMIT.total_seconds())
    except VendorFailed as error:
        return f"{CHECK} couldn't run: {error}"
    finally:
        docker.remove_container(name)
    if not REFUSED <= code <= CONNECTED:
        return f"{CHECK} couldn't check: it exited {code}"
    return [each for number, each in enumerate(TARGETS) if (code - REFUSED) >> number & 1]
