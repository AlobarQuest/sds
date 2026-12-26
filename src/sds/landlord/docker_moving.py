"""What a takeover's move needs of Docker (`move_app`), beside the proof's calls: a running
container as it stands, who is on a network, and a join and a leave."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from ipaddress import IPv4Address
from typing import Any, Final, Protocol
from urllib.parse import quote

from sds.checks.json_object import object_from
from sds.landlord.docker import MIB, NANO_PER_MILLICORE, _container, _ipv4
from sds.landlord.docker_proof import ProofDocker, ProvingDocker
from sds.landlord.setups import Limits
from sds.landlord.vendors import Container, VendorFailed

HEALTHY: Final = "healthy"


@dataclass(frozen=True)
class Stood:
    """A container as it stands: its health in Docker's word, empty when nothing checks it, its
    limits, whether it publishes a port of the server's, and the names its networks give it. What
    it's told at its start can hold a secret, so it's only ever asked whether it names something."""

    container: Container
    health: str
    limits: Limits
    publishes_a_port: bool
    aliases: frozenset[str]
    told: tuple[str, ...] = field(repr=False)

    @property
    def names(self) -> frozenset[str]:
        """Every name another container on its networks can reach it by."""
        return self.aliases | {self.container.name}

    def is_told(self, name: str) -> bool:
        return any(name in each for each in self.told)


class MovingDocker(ProofDocker, Protocol):
    """Each method raises `VendorFailed` when Docker fails or answers outside what it states."""

    def stood(self, name: str) -> Stood | None:
        """The container named `name`, or whose id that is, as it stands; None when there's none."""
        ...

    def members(self, network: str) -> Mapping[str, IPv4Address | None]:
        """Each running container on `network`, by its id, with its address there."""
        ...

    def connect(self, name: str, network: str, address: IPv4Address | None = None) -> None:
        """Puts the container on `network`."""
        ...

    def disconnect(self, name: str, network: str) -> None:
        """Takes the container off `network`."""
        ...


class DockerForMoves(ProvingDocker):
    def stood(self, name: str) -> Stood | None:
        status, body = self._call("GET", f"/containers/{quote(name)}/json", None, (200, 404))
        return None if status == 404 else _stood(object_from(body) or {})

    def members(self, network: str) -> Mapping[str, IPv4Address | None]:
        _, body = self._call("GET", f"/networks/{quote(network)}", None, (200,))
        listed = (object_from(body) or {}).get("Containers")
        if not isinstance(listed, dict) or not all(isinstance(e, dict) for e in listed.values()):
            raise VendorFailed("Docker's network doesn't list its containers")
        return {
            container: _ipv4(str(each.get("IPv4Address", "")).split("/")[0])
            for container, each in listed.items()
        }


def _stood(given: dict[str, Any]) -> Stood:
    host, config, state = (_part(given, key) for key in ("HostConfig", "Config", "State"))
    networks = _part(_part(given, "NetworkSettings"), "Networks")
    cpus, memory, told = host.get("NanoCpus"), host.get("Memory"), config.get("Env") or []
    if type(cpus) is not int or type(memory) is not int:
        raise VendorFailed("Docker doesn't say the container's limits")
    if not isinstance(told, list) or not all(isinstance(each, str) for each in told):
        raise VendorFailed("Docker doesn't say what the container is told")
    bindings = host.get("PortBindings") or {}
    if not isinstance(bindings, dict):
        raise VendorFailed("Docker doesn't say which ports the container publishes")
    health = state.get("Health")
    said = health.get("Status") if isinstance(health, dict) else ""
    return Stood(
        container=_container(given),
        health=said if isinstance(said, str) else "",
        limits=Limits(-(-cpus // NANO_PER_MILLICORE), -(-memory // MIB)),
        publishes_a_port=host.get("PublishAllPorts") is True or any(bindings.values()),
        aliases=frozenset(each for one in networks.values() for each in _aliases(one)),
        told=tuple(told),
    )


def _part(given: Mapping[str, Any], key: str) -> dict[str, Any]:
    part = given.get(key)
    if not isinstance(part, dict):
        raise VendorFailed(f"Docker's container doesn't give its {key}")
    return part


def _aliases(network: object) -> list[str]:
    if not isinstance(network, dict):
        raise VendorFailed("Docker doesn't say the container's names on a network")
    given = network.get("Aliases")
    if given is None:
        return []
    if not isinstance(given, list) or not all(isinstance(each, str) for each in given):
        raise VendorFailed("Docker doesn't say the container's names on a network")
    return given
