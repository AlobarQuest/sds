"""A fake Docker, as the landlord's launches, backups, and migrations use it: each container's
filesystem is a folder, and a command runs as a Python function. Nothing here reaches Docker."""

import io
import os
import shutil
import tarfile
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, replace
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path

from sds.landlord.docker import ERRORS_CAP
from sds.landlord.docker_moving import HEALTHY, Stood
from sds.landlord.docker_proof import NO_NETWORK
from sds.landlord.launch_network import CONNECTED, CONTROL_NETWORK, REFUSED
from sds.landlord.setups import Limits
from sds.landlord.vendors import (
    Container,
    Executed,
    NewContainer,
    NewRun,
    PastCap,
    PathKind,
    VendorFailed,
)


@dataclass
class FakeContainer:
    new: NewContainer | NewRun
    root: Path
    networks: list[str]
    started: bool = False


@dataclass
class FakeProxy:
    """A container outside the launches, by its address on each network it's on, and the image it
    was created from."""

    addresses: dict[str, IPv4Address]
    running: bool = True
    image: str = ""


def _timeout(docker, root, arguments):
    """coreutils' `timeout -k <s> <limit>s <command>`: runs the command, as the fake runs it."""
    _, _, _, *command = arguments
    return docker.programs[command[0]](root, command[1:])


def _id(docker, arguments):
    """`id -u` or `id -g`: the container process's uid or gid."""
    uid, gid = docker.process_user
    return 0, f"{uid if arguments == ['-u'] else gid}\n".encode()


def _remove(docker, root, arguments):
    assert arguments[:2] == ["-f", "--"]
    for path in arguments[2:]:
        (root / path).unlink(missing_ok=True)
    return 0, b""


class FakeDocker:
    """Docker, with each container's filesystem a folder under `root`. A command runs as one of
    `programs`, by its first argument, given the folder it runs in and its other arguments. Each
    method in `failing` raises `VendorFailed`; a probe exits `probe_exit`, and a migration's run
    `run_exit`; `start_run` and `wait_run` in `failing` fail a migration's run alone. A network with
    a container attached isn't removed. `id` gives `process_user`'s uid or gid. The first
    `failing_connects` connects of the hosting's containers fail. Each build is
    recorded with all it was given and its network's subnet and labels, and raises `build_raises`
    when it's set; each container, image, and network removed is recorded by its name."""

    def __init__(self, root):
        self.root = root
        self.containers_: dict[str, FakeContainer] = {}
        self.networks_: dict[str, tuple[str, dict]] = {}
        # Each container outside the launches, by its name; and each connect and disconnect of one.
        self.others: dict[str, FakeProxy] = {}
        self.moved: list[tuple[str, ...]] = []
        # Each container of the hosting's, by its id; its connects and disconnects are in `moved`.
        self.hosted: dict[str, Container] = {}
        # What differs of how one stands, by its id, from a healthy one with these limits.
        self.standing: dict[str, dict] = {}
        # What an inspect says of a hosted one's health, by its id, at each look; else nothing.
        self.health_of: dict[str, Callable[[], str]] = {}
        self.limits = Limits(500, 256)
        self.failing_connects = 0
        self.failing: set[str] = set()
        self.probe_exit = REFUSED
        self.control_exit = CONNECTED
        self.pulled: list[str] = []
        self.created: list[tuple[str, NewContainer]] = []
        self.executed: list[tuple[str, tuple[str, ...]]] = []
        self.given: list[bytes] = []
        self.put: list[bytes] = []
        self.kept_owners: list[bool] = []
        self.archived = 0
        self.process_user = (1000, 1001)
        self.builds: list[dict] = []
        self.build_networks: list[tuple[str, dict]] = []
        self.build_raises: BaseException | None = None
        self.removed_networks: list[str] = []
        self.images: set[str] = set()
        self.image_labels: dict[str, dict[str, str]] = {}
        self.image_ids: dict[str, str] = {}
        self.created_runs: list[tuple[str, NewRun]] = []
        self.started_runs: list[str] = []
        self.removed: list[str] = []
        self.run_exit = 0
        self.programs = {
            "id": lambda root, arguments: _id(self, arguments),
            "timeout": lambda root, arguments: _timeout(self, root, arguments),
            "rm": lambda root, arguments: _remove(self, root, arguments),
        }

    def _fail(self, what):
        if what in self.failing:
            raise VendorFailed(f"Docker answered 500 to {what}")

    def ensure_image(self, image):
        self._fail("ensure_image")
        self.pulled.append(image)

    def create_network(self, name, subnet, labels):
        self._fail("create_network")
        if name in self.networks_:
            raise VendorFailed("Docker answered 409 to POST /networks/create")
        self.networks_[name] = (subnet, dict(labels))

    def remove_network(self, name):
        self._fail("remove_network")
        if any(name in container.networks for container in self.containers_.values()):
            raise VendorFailed("Docker answered 403 to DELETE /networks")
        if self.networks_.pop(name, None) is not None:
            self.removed_networks.append(name)

    def subnets(self):
        return frozenset(subnet for subnet, _ in self.networks_.values())

    def networks(self, label):
        return [
            Container(n, labels) for n, (_, labels) in self.networks_.items() if label in labels
        ]

    def create_container(self, name, new):
        self._fail("create_container")
        if name in self.containers_:
            raise VendorFailed("Docker answered 409 to POST /containers/create")
        if new.network not in {*self.networks_, CONTROL_NETWORK, NO_NETWORK}:
            raise VendorFailed("Docker answered 404 to POST /containers/create")
        root = self.root / name
        (root / new.folder.lstrip("/")).mkdir(parents=True, exist_ok=True)
        self.containers_[name] = FakeContainer(new, root, [new.network])
        self.created.append((name, new))

    def build_image(self, image, context, dockerfile, **limits):
        self.builds.append({"image": image, "context": context, "dockerfile": dockerfile, **limits})
        if limits["network"] not in self.networks_:
            raise VendorFailed("Docker answered 404 to POST /build")
        self.build_networks.append(self.networks_[limits["network"]])
        self._fail("build_image")
        if self.build_raises is not None:
            raise self.build_raises
        self.images.add(image)
        self.image_labels[image] = dict(limits.get("labels", {}))
        self.image_ids[image] = f"sha256:{len(self.builds):064x}"

    def image_id(self, image):
        self._fail("image_id")
        return self.image_ids.get(image, f"sha256:{image}") if image in self.images else None

    def is_image_used(self, image):
        self._fail("is_image_used")
        found = self.image_id(image)
        made = [each.new.image for each in self.containers_.values()]
        return image in made or any(each.image_id == found for each in self.hosted.values())

    def labelled_images(self, label):
        return [
            Container(image, labels)
            for image, labels in self.image_labels.items()
            if image in self.images and label in labels
        ]

    def remove_image(self, image, *, used=True):
        self._fail("remove_image")
        if not used and self.is_image_used(image):
            raise VendorFailed("Docker answered 409 to DELETE /images")
        self.images.discard(image)
        self.removed.append(image)

    def create_run(self, name, new):
        self._fail("create_run")
        if name in self.containers_ or new.image not in self.images:
            raise VendorFailed("Docker answered 409 to POST /containers/create")
        root = self.root / name
        root.mkdir(parents=True, exist_ok=True)
        self.containers_[name] = FakeContainer(new, root, [new.network])
        self.created_runs.append((name, new))

    def start(self, name):
        if "start" in self.failing:
            # As the adapter says it, with the call's path.
            raise VendorFailed(f"Docker answered 500 to POST /containers/{name}/start")
        is_a_run = isinstance(self.containers_[name].new, NewRun)
        if is_a_run:
            self._fail("start_run")
        self.containers_[name].started = True
        if is_a_run:
            self.started_runs.append(name)

    def wait(self, name, timeout):
        self._fail("wait")
        if isinstance(self.containers_[name].new, NewRun):
            self._fail("wait_run")
            return self.run_exit
        if self.containers_[name].new.network == CONTROL_NETWORK:
            return self.control_exit
        return self.probe_exit

    def _as_listed(self, name):
        container = self.containers_[name]
        networks = tuple(sorted(container.networks))
        return Container(name, dict(container.new.labels), networks, container.started)

    def inspect(self, name):
        self._fail("inspect")
        if (hosted := self._hosted(name)) is not None:
            found = self.hosted[hosted]
            return (
                replace(found, health=self.health_of[hosted]())
                if hosted in self.health_of
                else found
            )
        if name in self.others:
            other = self.others[name]
            return Container(name, {}, tuple(sorted(other.addresses)), other.running, other.image)
        return self._as_listed(name) if name in self.containers_ else None

    def _hosted(self, name):
        """The id of the hosting's container with the name or the id `name`, if there's one."""
        return next((i for i, each in self.hosted.items() if name in (i, each.name)), None)

    def stood(self, name):
        self._fail("stood")
        hosted = self._hosted(name)
        if hosted is None:
            return None
        found = self.hosted[hosted]
        as_it_is = {
            "health": HEALTHY,
            "limits": self.limits,
            "publishes_a_port": False,
            "aliases": frozenset({found.name, found.id[:12]}),
            "told": (),
        }
        return Stood(container=found, **(as_it_is | self.standing.get(hosted, {})))

    def members(self, network):
        self._fail("members")
        first = IPv4Network(self.networks_[network][0]).network_address + 2
        return {
            each.id: first + at
            for at, each in enumerate(self.hosted.values())
            if each.running and network in each.networks
        }

    def pinned_image(self, name):
        self._fail("pinned_image")
        return "registry.example.test/made-up/postgres@sha256:" + "12" * 32

    def address_on(self, name, network):
        self._fail("address_on")
        return self.others[name].addresses.get(network) if name in self.others else None

    def subnet_of(self, network):
        self._fail("subnet_of")
        if network not in self.networks_:
            raise VendorFailed("Docker answered 404 to GET /networks")
        return IPv4Network(self.networks_[network][0])

    def connect(self, name, network, address=None):
        self._fail("connect")
        if (hosted := self._hosted(name)) is not None:
            self._connect_hosted(hosted, network)
            return
        if network in self.others[name].addresses:
            raise VendorFailed("Docker answered 403 to POST /networks/connect")
        assert address is not None, "the proxy is only ever put at a fixed address"
        self.others[name].addresses[network] = address
        self.moved.append(("connect", name, network))

    def _connect_hosted(self, container, network):
        found = self.hosted[container]
        if self.failing_connects:
            self.failing_connects -= 1
            raise VendorFailed("Docker answered 500 to POST /networks/connect")
        if network not in self.networks_ or network in found.networks:
            raise VendorFailed("Docker answered 403 to POST /networks/connect")
        self.hosted[container] = replace(found, networks=(*found.networks, network))
        self.moved.append(("connect", found.name, network))

    def containers(self, label):
        self._fail("containers")
        key, _, value = label.partition("=")
        listed = [*map(self._as_listed, self.containers_), *self.hosted.values()]
        return [e for e in listed if key in e.labels and value in ("", e.labels[key])]

    def running_named(self, prefix):
        self._fail("running_named")
        named = [n for n in (*self.containers_, *self.others) if n.startswith(prefix)]
        return [
            self._as_listed(n) if n in self.containers_ else Container(n, {}, running=True)
            for n in named
            if n in self.containers_ or self.others[n].running
        ]

    def remove_container(self, name):
        self._fail("remove_container")
        container = self.containers_.pop(name, None)
        if container is not None:
            shutil.rmtree(container.root)
            self.removed.append(name)

    def disconnect(self, name, network):
        self._fail("disconnect")
        if (hosted := self._hosted(name)) is not None:
            found = self.hosted[hosted]
            left = tuple(each for each in found.networks if each != network)
            self.hosted[hosted] = replace(found, networks=left)
            self.moved.append(("disconnect", found.name, network))
            return
        if name in self.others:
            del self.others[name].addresses[network]
            self.moved.append(("disconnect", name, network))
            return
        self.containers_[name].networks.remove(network)

    def put_archive(self, name, folder, archive, *, keep_owners=False):
        self._fail("put_archive")
        self.put.append(archive)
        self.kept_owners.append(keep_owners)
        into = self.containers_[name].root / folder.lstrip("/")
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for member in tar.getmembers():
                existing = into / member.name
                if existing.exists() and not existing.is_dir():
                    existing.chmod(0o600)
                    existing.unlink()
            tar.extractall(into, filter="tar")

    @contextmanager
    def archive(self, name, folder):
        self._fail("archive")
        self.archived += 1
        archived = io.BytesIO()
        path = self.containers_[name].root / folder.lstrip("/")
        with tarfile.open(fileobj=archived, mode="w") as tar:
            tar.add(path, arcname=path.name)
        archived.seek(0)
        yield archived

    def kind(self, name, path):
        self._fail("kind")
        found = self.containers_[name].root / path.lstrip("/")
        if not os.path.lexists(found):
            return None
        if found.is_symlink():
            return PathKind.SYMLINK
        return PathKind.FOLDER if found.is_dir() else PathKind.FILE

    def execute(self, name, command, folder, timeout, cap):
        self._fail("execute")
        self.executed.append((name, tuple(command)))
        root = self.containers_[name].root / folder.lstrip("/")
        code, output, *_ = self.programs[command[0]](root, list(command[1:]))
        return Executed(code, output[-cap:], len(output) > cap)

    def execute_into(self, name, command, into, timeout, cap):
        """Runs the command as `execute` does, in no folder, writing its output into `into`; its
        exit code and the end of its errors."""
        self._fail("execute_into")
        self.executed.append((name, tuple(command)))
        code, output, *errors = self.programs[command[0]](None, list(command[1:]))
        if len(output) > cap:
            into.write(output[:cap])
            raise PastCap(f"the command's output ran past {cap} bytes")
        into.write(output)
        written = errors[0] if errors else b""
        return Executed(code, written[-ERRORS_CAP:], len(written) > ERRORS_CAP)

    def execute_from(self, name, command, given, timeout):
        """Runs the command as `execute_into` does, and keeps what it's given on its input."""
        self._fail("execute_from")
        self.executed.append((name, tuple(command)))
        self.given.append(b"".join(given.pieces()))
        code, output, *_ = self.programs[command[0]](None, list(command[1:]))
        return Executed(code, output[-ERRORS_CAP:], len(output) > ERRORS_CAP)
