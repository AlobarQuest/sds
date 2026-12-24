"""Whether a client's containers can still ask their DNS servers with the firewall's rules in place.

On a network of the client's, a container asks Docker's own DNS server, which asks the servers that
Docker is given. Docker asks from the container's network, where the rules hold, when a server is:

- in `dns` in Docker's own settings, `/etc/docker/daemon.json`; or
- in the server's `/etc/resolv.conf`, when `daemon.json` gives none and Docker is older than
  `ASKS_FROM_THE_SERVER`. That version and later ask those from the server itself, and every
  version asks a loopback one so, such as systemd's: on these networks Docker doesn't read
  systemd's own list of servers.

A private or link-local one asked so would never answer a member's app, so the run stops before the
rules go in, with a person's step. Docker's settings are the whole server's, and a change to them
needs a restart of Docker, so the kit changes neither.
"""

from ipaddress import IPv4Address, ip_address
from pathlib import Path
from typing import Final

from kit_run import Kit, StopRun, a_persons_step

from sds.checks.json_object import object_from
from sds.checks.result import Answer, Result
from sds.landlord.launch_network import NOT_PUBLIC
from sds.landlord.vendors import VendorFailed

CHECK: Final = "clients' DNS"
DAEMONS_SETTINGS: Final = "etc/docker/daemon.json"
RESOLVERS: Final = "etc/resolv.conf"
ASKS_FROM_THE_SERVER: Final = 28
PERSONS_STEP: Final = (
    "give Docker public DNS servers, as `docs/operations/server-run.md` says under The firewall"
)


def dns_check(kit: Kit) -> Result:
    try:
        servers = _asked_from_a_containers_network(kit)
    except (OSError, ValueError, VendorFailed) as error:
        # Not swallowed: what can't be read is couldn't check, with the reason.
        named = str(error) if isinstance(error, VendorFailed) else type(error).__name__
        return Result(
            CHECK, Answer.COULDNT_CHECK, f"Docker's DNS servers couldn't be read: {named}"
        )
    refused = [str(each) for each in servers if any(each in network for network in NOT_PUBLIC)]
    if refused:
        reason = f"a client's container asks {', '.join(refused)}, which the firewall refuses"
        return Result(CHECK, Answer.FAILED, reason)
    return Result(CHECK, Answer.PASSED)


def check_the_dns(kit: Kit) -> bool:
    result = dns_check(kit)
    if result.answer is Answer.FAILED:
        raise a_persons_step(result.reason, PERSONS_STEP)
    if result.answer is not Answer.PASSED:
        raise StopRun(result.answer, result.reason)
    return False


def _asked_from_a_containers_network(kit: Kit) -> list[IPv4Address]:
    text = _read(kit.root / DAEMONS_SETTINGS)
    settings = object_from(text) if text.strip() else {}
    if settings is None:
        raise ValueError("Docker's settings aren't a JSON object")
    given = settings.get("dns") or []
    if not isinstance(given, list):
        raise ValueError("Docker's DNS servers aren't a list")
    if not given:
        ran = kit.server.run(["docker", "version", "--format", "{{.Server.Version}}"])
        if ran.code != 0:
            raise VendorFailed("Docker gave no version")
        if int(ran.output.partition(".")[0]) >= ASKS_FROM_THE_SERVER:
            return []
        lines = [line.split() for line in _read(kit.root / RESOLVERS).splitlines()]
        given = [words[1] for words in lines if words[:1] == ["nameserver"] and len(words) > 1]
    # An IPv6 one may have a zone after a `%`, which `ip_address` reads.
    addresses = [ip_address(str(each)) for each in given]
    return [each for each in addresses if isinstance(each, IPv4Address)]


def _read(path: Path) -> str:
    """The file's text, or none when it isn't there, which Docker takes as nothing given."""
    return path.read_text() if path.exists() else ""
