"""The server the kit runs on, as root: its commands, and its Docker. Docker is reached over its
socket by the landlord's own adapter, with the few calls only the kit makes added; a command is run
only for what needs its standard input or the server itself. A secret goes on a command's standard
input or in a file's archive, never on a command line (rule 23)."""

import io
import json
import subprocess
import tarfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import IO, Final
from urllib.parse import quote, urlencode

from sds.checks.json_object import list_from, object_from
from sds.instance.places import PLACED
from sds.landlord.docker import MIB, NANO_PER_MILLICORE
from sds.landlord.docker_input import DockerWithInput
from sds.landlord.vendors import PathKind, VendorFailed

# How long a command may take: a pull of an image is the longest.
COMMAND_LIMIT: Final = 600.0
# The largest file the kit reads back from a container.
LARGEST_FILE: Final = 1024 * 1024
SECRET_MODE: Final = 0o400


@dataclass(frozen=True)
class Ran:
    """A command's exit code and its standard output. Its errors aren't kept: they can hold what
    it was given."""

    code: int
    output: str


@dataclass(frozen=True)
class Network:
    name: str
    id: str
    labels: Mapping[str, str]
    subnets: tuple[str, ...]
    internal: bool
    # The part of each subnet that Docker gives addresses from, where it isn't the whole.
    ranges: tuple[str, ...] = ()


@dataclass(frozen=True)
class Details:
    """What a container runs as: its image as it was named, its limits, its environment, its host
    entries, its networks, its access, and its mounts."""

    name: str
    # Docker's own for this one container. One that replaces it can take its name, not this.
    id: str
    image: str
    cpu_millicores: int
    memory_mib: int
    environment: Mapping[str, str]
    hosts: frozenset[str]
    networks: frozenset[str]
    running: bool
    # Whether its root file system is read-only, and it has no capability and can gain none.
    least_access: bool
    # Each mount's source, `volume` or the server's own path, and where it is in the container.
    mounts: frozenset[tuple[str, str]]
    # Whether it stays as it is until something starts it, as after a person's stop or pause. One
    # that keeps failing at its start isn't: Docker starts it again by itself.
    stopped: bool = False


class Server(DockerWithInput):
    def run(self, command: Sequence[str], given: str | None = None) -> Ran:
        """Runs `command` on the server, with `given` on its standard input."""
        try:
            done = subprocess.run(
                command,
                input=given,
                stdin=subprocess.DEVNULL if given is None else None,
                capture_output=True,
                text=True,
                timeout=COMMAND_LIMIT,
            )
        except (OSError, UnicodeError, subprocess.TimeoutExpired) as error:
            why = type(error).__name__
            raise VendorFailed(f"{command[0]} couldn't be run: {why}") from None
        return Ran(done.returncode, done.stdout)

    def every_network(self) -> list[Network]:
        _, body = self._call("GET", "/networks", None, (200,))
        listed = list_from(body)
        if listed is None:
            raise VendorFailed("Docker's list of networks isn't a list")
        return [_network(each) for each in listed]

    def make_network(
        self,
        name: str,
        subnet: str,
        labels: Mapping[str, str],
        *,
        internal: bool,
        others: str | None = None,
    ) -> None:
        """Makes a network whose containers get an address from `others`, or from the whole subnet
        when it isn't given."""
        config = {"Subnet": subnet} | ({} if others is None else {"IPRange": others})
        body = {
            "Name": name,
            "Driver": "bridge",
            "Internal": internal,
            # The firewall's rules are IPv4's alone, so a daemon's own default never adds IPv6.
            "EnableIPv6": False,
            "Labels": dict(labels),
            "IPAM": {"Config": [config]},
        }
        self._call("POST", "/networks/create", body, (201,))

    def members(self, network: str) -> frozenset[str]:
        """The names of the containers on `network`."""
        _, body = self._call("GET", f"/networks/{quote(network)}", None, (200,))
        on = (object_from(body) or {}).get("Containers")
        if on is not None and not isinstance(on, dict):
            raise VendorFailed("Docker's network doesn't list its containers")
        names = [
            each.get("Name") if isinstance(each, dict) else None for each in (on or {}).values()
        ]
        if not all(isinstance(name, str) for name in names):
            raise VendorFailed("Docker's network lists a container with no name")
        return frozenset(str(name) for name in names)

    def named(self, prefix: str) -> list[str]:
        """The names of the containers, running or not, that start with `prefix`."""
        return [name for name in self._listed({"name": [prefix]}) if name.startswith(prefix)]

    def attached(self, network: str) -> list[str]:
        """The names of the containers, running or not, that `network` is given to. `members` lists
        only those that run now."""
        return self._listed({"network": [network]})

    def _listed(self, filters: Mapping[str, list[str]]) -> list[str]:
        query = urlencode({"all": "1", "filters": json.dumps(filters)})
        _, body = self._call("GET", f"/containers/json?{query}", None, (200,))
        listed = list_from(body)
        objects = [each for each in listed or [] if isinstance(each, dict)]
        if listed is None or len(objects) != len(listed):
            raise VendorFailed("Docker's list of containers isn't a list of objects")
        return sorted(str((each.get("Names") or [""])[0]).lstrip("/") for each in objects)

    def details(self, name: str) -> Details | None:
        status, body = self._call("GET", f"/containers/{quote(name)}/json", None, (200, 404))
        return None if status == 404 else _details(object_from(body) or {})

    def restart(self, name: str) -> None:
        self._call("POST", f"/containers/{quote(name)}/restart", None, (204,))

    def read_file(self, name: str, path: str) -> bytes | None:
        """What the file at `path` in the container holds, running or not; None when nothing is
        there."""
        kind = self.kind(name, path)
        if kind is None:
            return None
        if kind is not PathKind.FILE:
            raise VendorFailed("a placed path in a container isn't a file")
        with self.archive(name, path) as stream, _reading(stream) as tar:
            for member in tar:
                read = tar.extractfile(member) if member.size <= LARGEST_FILE else None
                if read is not None:
                    return read.read()
        raise VendorFailed("a placed file couldn't be read back")

    def owner(self, name: str, folder: str) -> tuple[int, int]:
        """The uid and gid that own `folder` in the container, running or not."""
        with self.archive(name, folder) as stream, _reading(stream) as tar:
            for member in tar:
                return member.uid, member.gid
        raise VendorFailed("a folder's owner couldn't be read")

    def write_file(
        self, name: str, folder: str, file: str, data: bytes, mode: int, owner: tuple[int, int]
    ) -> None:
        """Puts `data` in the container, running or not, as `folder`/`file`."""
        archived = io.BytesIO()
        with tarfile.open(fileobj=archived, mode="w", format=tarfile.PAX_FORMAT) as tar:
            entry = tarfile.TarInfo(file)
            entry.size, entry.mode = len(data), mode
            entry.uid, entry.gid = owner
            tar.addfile(entry, io.BytesIO(data))
        self.put_archive(name, folder, archived.getvalue(), keep_owners=True)

    def place_file(self, name: str, file: str, data: bytes) -> None:
        """Puts `data` under `/run/sds` in the container, for that folder's owner alone, who is the
        container's own user."""
        folder = str(PLACED)
        self.write_file(name, folder, file, data, SECRET_MODE, self.owner(name, folder))


def _reading(stream: IO[bytes]) -> tarfile.TarFile:
    return tarfile.open(fileobj=stream, mode="r|")


def _network(given: object) -> Network:
    network = given if isinstance(given, dict) else {}
    configs = (network.get("IPAM") or {}).get("Config") or []
    name, identity, labels = network.get("Name"), network.get("Id"), network.get("Labels") or {}
    subnets = [each.get("Subnet") if isinstance(each, dict) else None for each in configs]
    ranges = [str(e["IPRange"]) for e in configs if isinstance(e, dict) and e.get("IPRange")]
    if not all(isinstance(each, str) for each in (name, identity, *subnets)):
        raise VendorFailed("Docker's list holds a network with no name, id, or subnet")
    return Network(
        str(name),
        str(identity),
        labels,
        tuple(map(str, subnets)),
        network.get("Internal") is True,
        tuple(ranges),
    )


def _details(given: dict) -> Details:
    config, host = given.get("Config") or {}, given.get("HostConfig") or {}
    image, cpus, memory = config.get("Image"), host.get("NanoCpus"), host.get("Memory")
    if not isinstance(image, str) or type(cpus) is not int or type(memory) is not int:
        raise VendorFailed("Docker doesn't give a container's image and limits")
    if not isinstance(identity := given.get("Id"), str) or not identity:
        raise VendorFailed("Docker doesn't give a container's ID")
    pairs = [each.partition("=") for each in config.get("Env") or []]
    state = given.get("State") or {}
    running, restarting = state.get("Running") is True, state.get("Restarting") is True
    return Details(
        name=str(given.get("Name", "")).lstrip("/"),
        id=identity,
        image=image,
        cpu_millicores=cpus // NANO_PER_MILLICORE,
        memory_mib=memory // MIB,
        environment={name: value for name, _, value in pairs},
        hosts=frozenset(host.get("ExtraHosts") or []),
        networks=frozenset((given.get("NetworkSettings") or {}).get("Networks") or {}),
        # Docker calls a container that keeps failing at its start running, between its tries.
        running=running and not restarting,
        least_access=_has_the_least_access(host),
        mounts=frozenset(_mount(each) for each in given.get("Mounts") or []),
        stopped=not (running or restarting) or state.get("Paused") is True,
    )


def _mount(given: Mapping[str, object]) -> tuple[str, str]:
    source = "volume" if given.get("Type") == "volume" else str(given.get("Source"))
    return source, str(given.get("Destination"))


def _has_the_least_access(host: Mapping[str, object]) -> bool:
    # Docker gives the one security option as it was asked for, with a value or without.
    return (
        host.get("ReadonlyRootfs") is True
        and host.get("CapDrop") == ["ALL"]
        and not host.get("CapAdd")
        and host.get("SecurityOpt") in (["no-new-privileges"], ["no-new-privileges:true"])
        and host.get("Privileged") is not True
    )
