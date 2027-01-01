"""The Docker adapter: Docker's Engine API, version `API`, over the Unix socket whose path is a
setting, with the standard library alone. Docker access is the hosting credential, so only the
landlord holds it (rule 18).

Each call checks Docker's status before using its reply (rule 30). Anything else raises
`VendorFailed`, naming the call and Docker's status, never Docker's text, which can quote what was
sent.
"""

import base64
import http.client
import json
import struct
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from ipaddress import IPv4Address, IPv4Network, ip_address
from typing import IO, Final
from urllib.parse import quote, urlencode

from sds.checks.json_object import list_from, object_from
from sds.landlord.unix_http import UnixConnection
from sds.landlord.vendors import (
    BuildFailed,
    Container,
    Executed,
    NewContainer,
    NewRun,
    PastCap,
    PathKind,
    VendorFailed,
)

API: Final = "/v1.44"
TIMEOUT: Final = 60.0
# The tag Docker lists for an image with none.
UNTAGGED: Final = "<none>:<none>"
# How long a pull may take before it's given up.
PULL_TIMEOUT: Final = 600.0
# Go's `os.FileMode` type bits, as Docker's path stat gives them.
GO_FOLDER: Final = 1 << 31
GO_SYMLINK: Final = 1 << 27
GO_TYPES: Final = GO_FOLDER | GO_SYMLINK | (1 << 26) | (1 << 25) | (1 << 24) | (1 << 21) | (1 << 19)
NANO_PER_MILLICORE: Final = 1_000_000
# A build's CPU limit is a quota of microseconds in each period: a millicore is 100 of 100000.
CPU_PERIOD: Final = 100_000
QUOTA_PER_MILLICORE: Final = CPU_PERIOD // 1000
MIB: Final = 1024 * 1024
# The most processes one container may run at once, so a command can't take the server's.
MOST_PROCESSES: Final = 4096
STAT_HEADER: Final = "X-Docker-Container-Path-Stat"
# A frame of an exec's output: one byte for its stream, three empty, four for its length.
FRAME: Final = struct.Struct(">BxxxL")
STDOUT: Final = 1
STDERR: Final = 2
# The most of a streamed exec's standard error kept: its end.
ERRORS_CAP: Final = 4096
STARTED: Final = {"Detach": False, "Tty": False}
# The most of one line of a build's output read at once; a longer line is read in pieces.
BUILD_LINE_CAP: Final = 64 * 1024
BUILD_PAST_ITS_LIMIT: Final = "the build ran past its time limit"
type Body = Mapping[str, object] | None


class Docker:
    def __init__(self, socket_path: str) -> None:
        self._socket = socket_path

    def __repr__(self) -> str:
        return f"Docker({self._socket})"

    def ensure_image(self, image: str) -> None:
        if self._call("GET", f"/images/{quote(image, safe='')}/json", None, (200, 404))[0] == 200:
            return
        self._call("POST", "/images/create?" + urlencode({"fromImage": image}), None, (200,))
        self._call("GET", f"/images/{quote(image, safe='')}/json", None, (200,))

    def create_network(self, name: str, subnet: str, labels: Mapping[str, str]) -> None:
        body = {
            "Name": name,
            "Driver": "bridge",
            # The firewall's rules are IPv4's alone, so a daemon's own default never adds IPv6.
            "EnableIPv6": False,
            "Labels": dict(labels),
            "IPAM": {"Config": [{"Subnet": subnet}]},
        }
        self._call("POST", "/networks/create", body, (201,))

    def remove_network(self, name: str) -> None:
        self._call("DELETE", f"/networks/{quote(name)}", None, (204, 404))

    def subnets(self) -> frozenset[str]:
        _, body = self._call("GET", "/networks", None, (200,))
        return frozenset(
            config["Subnet"]
            for network in _list(body)
            for config in ((network.get("IPAM") or {}).get("Config") or [])
            if isinstance(config, dict) and isinstance(config.get("Subnet"), str)
        )

    def networks(self, label: str) -> list[Container]:
        query = urlencode({"filters": json.dumps({"label": [label]})})
        _, body = self._call("GET", f"/networks?{query}", None, (200,))
        return [Container(each["Name"], each.get("Labels") or {}) for each in _list(body)]

    def create_container(self, name: str, new: NewContainer) -> None:
        body = {
            "Image": new.image,
            "Entrypoint": list(new.command[:1]),
            "Cmd": list(new.command[1:]),
            "Env": [],
            "Labels": dict(new.labels),
            "WorkingDir": new.folder,
            "HostConfig": {
                "NanoCpus": new.cpu_millicores * NANO_PER_MILLICORE,
                "Memory": new.memory_mib * MIB,
                "MemorySwap": new.memory_mib * MIB,
                "NetworkMode": new.network,
                "SecurityOpt": ["no-new-privileges"],
                "CapDrop": ["ALL"],
                "PidsLimit": MOST_PROCESSES,
                "Dns": list(new.dns),
            },
        }
        self._call("POST", "/containers/create?" + urlencode({"name": name}), body, (201,))

    def build_image(
        self,
        image: str,
        context: bytes,
        dockerfile: str,
        *,
        cpu_millicores: int,
        memory_mib: int,
        timeout: float,
        labels: Mapping[str, str],
        network: str,
    ) -> None:
        query = urlencode(
            {
                "t": image,
                "dockerfile": dockerfile,
                "rm": "1",
                "forcerm": "1",
                "memory": memory_mib * MIB,
                "memswap": memory_mib * MIB,
                "cpuperiod": CPU_PERIOD,
                "cpuquota": cpu_millicores * QUOTA_PER_MILLICORE,
                "labels": json.dumps(dict(labels)),
                "networkmode": network,
            }
        )
        deadline = time.monotonic() + timeout
        connection = UnixConnection(self._socket, timeout)
        try:
            headers = {"Content-Type": "application/x-tar"}
            connection.request("POST", f"{API}/build?{query}", body=context, headers=headers)
            reply = connection.getresponse()
            if reply.status != 200:
                raise VendorFailed(f"Docker answered {reply.status} to POST /build")
            built = _build_output(connection, reply, deadline)
        except TimeoutError:
            raise VendorFailed(BUILD_PAST_ITS_LIMIT) from None
        except (OSError, http.client.HTTPException) as error:
            raise VendorFailed(f"Docker gave no answer: {type(error).__name__}") from None
        finally:
            # Closing the connection ends a build that's still going: Docker cancels it.
            connection.close()
        if not built:
            raise BuildFailed("Docker's build of the image failed")
        self._call("GET", f"/images/{quote(image, safe='')}/json", None, (200,))

    def labelled_images(self, label: str) -> list[Container]:
        query = urlencode({"filters": json.dumps({"label": [label]})})
        _, body = self._call("GET", f"/images/json?{query}", None, (200,))
        return [
            Container(tag, _labels(each.get("Labels")))
            for each in _list(body)
            for tag in each.get("RepoTags") or []
            if isinstance(tag, str) and tag != UNTAGGED
        ]

    def image_id(self, image: str) -> str | None:
        status, body = self._call("GET", f"/images/{quote(image, safe='')}/json", None, (200, 404))
        if status == 404:
            return None
        found = _id(object_from(body) or {})
        if not found:
            raise VendorFailed("Docker gives no id for the image")
        return found

    def is_image_used(self, image: str) -> bool:
        query = urlencode({"all": "1", "filters": json.dumps({"ancestor": [image]})})
        _, body = self._call("GET", f"/containers/json?{query}", None, (200,))
        return bool(_list(body))

    def remove_image(self, image: str, *, used: bool = True) -> None:
        force = "?force=1" if used else ""
        self._call("DELETE", f"/images/{quote(image, safe='')}{force}", None, (200, 404))

    def create_run(self, name: str, new: NewRun) -> None:
        body = {
            "Image": new.image,
            "Entrypoint": list(new.command[:1]),
            "Cmd": list(new.command[1:]),
            "Env": [f"{key}={value}" for key, value in new.environment.values.items()],
            "Labels": dict(new.labels),
            "HostConfig": {
                "NanoCpus": new.cpu_millicores * NANO_PER_MILLICORE,
                "Memory": new.memory_mib * MIB,
                "MemorySwap": new.memory_mib * MIB,
                "NetworkMode": new.network,
                "SecurityOpt": ["no-new-privileges"],
                "PidsLimit": MOST_PROCESSES,
                # Rule 23: the run's output can hold a setting, so Docker keeps none of it.
                "LogConfig": {"Type": "none"},
            },
        }
        self._call("POST", "/containers/create?" + urlencode({"name": name}), body, (201,))

    def start(self, name: str) -> None:
        self._call("POST", f"/containers/{quote(name)}/start", None, (204, 304))

    def wait(self, name: str, timeout: float) -> int:
        _, body = self._call("POST", f"/containers/{quote(name)}/wait", None, (200,), timeout)
        code = (object_from(body) or {}).get("StatusCode")
        if type(code) is not int:
            raise VendorFailed("Docker's wait gave no exit code")
        return code

    def inspect(self, name: str) -> Container | None:
        status, body = self._call("GET", f"/containers/{quote(name)}/json", None, (200, 404))
        return _container(object_from(body) or {}) if status == 200 else None

    def address_on(self, name: str, network: str) -> IPv4Address | None:
        status, body = self._call("GET", f"/containers/{quote(name)}/json", None, (200, 404))
        if status != 200:
            return None
        settings = (object_from(body) or {}).get("NetworkSettings")
        networks = settings.get("Networks") if isinstance(settings, dict) else None
        on = networks.get(network) if isinstance(networks, dict) else None
        return _ipv4(on.get("IPAddress") if isinstance(on, dict) else None)

    def containers(self, label: str) -> list[Container]:
        query = urlencode({"all": "1", "filters": json.dumps({"label": [label]})})
        _, body = self._call("GET", f"/containers/json?{query}", None, (200,))
        return [_listed(each) for each in _list(body)]

    def running_named(self, prefix: str) -> list[Container]:
        query = urlencode({"filters": json.dumps({"name": [prefix]})})
        _, body = self._call("GET", f"/containers/json?{query}", None, (200,))
        found = [_listed(each) for each in _list(body)]
        return [each for each in found if each.name.startswith(prefix)]

    def remove_container(self, name: str) -> None:
        path = f"/containers/{quote(name)}?force=1&v=1"
        self._call("DELETE", path, None, (204, 404))

    def subnet_of(self, network: str) -> IPv4Network:
        _, body = self._call("GET", f"/networks/{quote(network)}", None, (200,))
        ipam = (object_from(body) or {}).get("IPAM")
        configs = ipam.get("Config") if isinstance(ipam, dict) else None
        given = [each.get("Subnet") if isinstance(each, dict) else "" for each in configs or []]
        try:
            [subnet] = [IPv4Network(str(each)) for each in given]
        except ValueError:
            raise VendorFailed("Docker's network has no one IPv4 subnet") from None
        return subnet

    def connect(self, name: str, network: str, address: IPv4Address | None = None) -> None:
        body: dict[str, object] = {"Container": name}
        if address is not None:
            body["EndpointConfig"] = {"IPAMConfig": {"IPv4Address": str(address)}}
        self._call("POST", f"/networks/{quote(network)}/connect", body, (200,))

    def disconnect(self, name: str, network: str) -> None:
        body = {"Container": name, "Force": True}
        self._call("POST", f"/networks/{quote(network)}/disconnect", body, (200, 404))

    def put_archive(
        self, name: str, folder: str, archive: bytes, *, keep_owners: bool = False
    ) -> None:
        asked = {"path": folder}
        if not keep_owners:
            asked["copyUIDGID"] = "1"
        query = urlencode(asked)
        path = f"/containers/{quote(name)}/archive?{query}"
        self._call("PUT", path, archive, (200,), content_type="application/x-tar")

    @contextmanager
    def archive(self, name: str, folder: str) -> Iterator[IO[bytes]]:
        query = urlencode({"path": folder})
        with self._streamed("GET", f"/containers/{quote(name)}/archive?{query}", None) as reply:
            yield reply

    def kind(self, name: str, path: str) -> PathKind | None:
        query = urlencode({"path": path})
        connection = UnixConnection(self._socket, TIMEOUT)
        try:
            connection.request("HEAD", f"{API}/containers/{quote(name)}/archive?{query}")
            reply = connection.getresponse()
            reply.read()
        except (OSError, http.client.HTTPException) as error:
            raise VendorFailed(f"Docker gave no answer: {type(error).__name__}") from None
        finally:
            connection.close()
        if reply.status == 404:
            return None
        if reply.status != 200:
            raise VendorFailed(f"Docker answered {reply.status} to a path's stat")
        return _kind(reply.getheader(STAT_HEADER))

    def execute(
        self, name: str, command: Sequence[str], folder: str, timeout: float, cap: int
    ) -> Executed:
        made = {"Cmd": list(command), "AttachStdout": True, "AttachStderr": True}
        exec_id = self._exec(name, made | {"WorkingDir": folder})
        with self._streamed("POST", f"/exec/{exec_id}/start", STARTED, timeout) as reply:
            output, cut = _tail(reply, cap)
        return Executed(self._exit_code(exec_id), output, cut)

    def execute_into(
        self, name: str, command: Sequence[str], into: IO[bytes], timeout: float, cap: int
    ) -> Executed:
        made = {"Cmd": list(command), "AttachStdout": True, "AttachStderr": True}
        exec_id = self._exec(name, made)
        deadline = time.monotonic() + timeout
        with self._streamed("POST", f"/exec/{exec_id}/start", STARTED, timeout) as reply:
            errors, cut = _copy(reply, into, cap, deadline)
        return Executed(self._exit_code(exec_id), errors, cut)

    def _exec(self, name: str, made: Mapping[str, object]) -> str:
        """The id of a new exec of `made` in the container."""
        _, body = self._call("POST", f"/containers/{quote(name)}/exec", made, (201,))
        exec_id = (object_from(body) or {}).get("Id")
        if not isinstance(exec_id, str) or not exec_id.isalnum():
            raise VendorFailed("Docker's exec gave no id")
        return exec_id

    def _exit_code(self, exec_id: str) -> int:
        _, body = self._call("GET", f"/exec/{exec_id}/json", None, (200,))
        code = (object_from(body) or {}).get("ExitCode")
        if type(code) is not int:
            raise VendorFailed("Docker's exec gave no exit code")
        return code

    def _call(
        self,
        method: str,
        path: str,
        body: Body | bytes,
        expected: tuple[int, ...],
        timeout: float = TIMEOUT,
        *,
        content_type: str = "application/json",
    ) -> tuple[int, bytes]:
        """Docker's status and body, when the status is one of `expected`."""
        timeout = PULL_TIMEOUT if path.startswith("/images/create") else timeout
        sent = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
        headers = {"Content-Type": content_type} if sent is not None else {}
        connection = UnixConnection(self._socket, timeout)
        try:
            connection.request(method, API + path, body=sent, headers=headers)
            reply = connection.getresponse()
            read = reply.read()
        except (OSError, http.client.HTTPException) as error:
            raise VendorFailed(f"Docker gave no answer: {type(error).__name__}") from None
        finally:
            connection.close()
        if reply.status not in expected:
            raise VendorFailed(f"Docker answered {reply.status} to {method} {_what(path)}")
        return reply.status, read

    @contextmanager
    def _streamed(
        self, method: str, path: str, body: Body, timeout: float = TIMEOUT
    ) -> Iterator[IO[bytes]]:
        connection = UnixConnection(self._socket, timeout)
        try:
            sent = None if body is None else json.dumps(body).encode()
            headers = {"Content-Type": "application/json"} if sent is not None else {}
            connection.request(method, API + path, body=sent, headers=headers)
            reply = connection.getresponse()
            if reply.status != 200:
                raise VendorFailed(f"Docker answered {reply.status} to {method} {_what(path)}")
            yield reply
        except (OSError, http.client.HTTPException) as error:
            raise VendorFailed(f"Docker gave no answer: {type(error).__name__}") from None
        finally:
            connection.close()


def _what(path: str) -> str:
    """The call's path without its query, which can hold a path in a container."""
    return path.split("?", 1)[0]


def _list(body: bytes) -> list[dict]:
    listed = list_from(body)
    objects = [each for each in listed or [] if isinstance(each, dict)]
    if listed is None or len(objects) != len(listed):
        raise VendorFailed("Docker's list isn't a list of objects")
    return objects


def _labels(given: object) -> dict[str, str]:
    if not isinstance(given, dict):
        return {}
    return {key: value for key, value in given.items() if isinstance(value, str)}


def _container(inspected: dict) -> Container:
    name = str(inspected.get("Name", "")).lstrip("/")
    config = inspected.get("Config") or {}
    labels, image = _labels(config.get("Labels")), config.get("Image")
    networks = (inspected.get("NetworkSettings") or {}).get("Networks") or {}
    state = inspected.get("State") or {}
    named = image if isinstance(image, str) else ""
    return Container(
        name,
        labels,
        tuple(sorted(networks)),
        state.get("Running") is True,
        named,
        _id(inspected),
        _text(inspected.get("Image")),
        _text((state.get("Health") or {}).get("Status")),
    )


def _ipv4(given: object) -> IPv4Address | None:
    if not isinstance(given, str):
        return None
    try:
        address = ip_address(given)
    except ValueError:
        # Not swallowed: an address Docker doesn't give as one is no address, which None says.
        return None
    return address if isinstance(address, IPv4Address) else None


def _listed(each: dict) -> Container:
    names = each.get("Names") or [""]
    networks = ((each.get("NetworkSettings") or {}).get("Networks")) or {}
    running = each.get("State") == "running"
    name = str(names[0]).lstrip("/")
    labels = _labels(each.get("Labels"))
    image_id = _text(each.get("ImageID"))
    return Container(
        name, labels, tuple(sorted(networks)), running, id=_id(each), image_id=image_id
    )


def _id(given: dict) -> str:
    return _text(given.get("Id"))


def _text(given: object) -> str:
    return given if isinstance(given, str) else ""


def _kind(header: str | None) -> PathKind:
    try:
        stat = object_from(base64.b64decode(header or "", validate=True))
    except ValueError:
        # Not swallowed: a stat Docker didn't give is couldn't check, raised here.
        stat = None
    mode = (stat or {}).get("mode")
    if type(mode) is not int:
        raise VendorFailed("Docker's path stat gave no mode")
    if mode & GO_SYMLINK:
        return PathKind.SYMLINK
    if mode & GO_FOLDER:
        return PathKind.FOLDER
    return PathKind.OTHER if mode & GO_TYPES else PathKind.FILE


def _build_output(
    connection: http.client.HTTPConnection, reply: IO[bytes], deadline: float
) -> bool:
    """Reads a build's output, a JSON object a line, until it ends, keeping none of it: whether
    the build passed, which a line naming an error says it didn't. `VendorFailed` for a line that
    isn't a JSON object, and past `deadline`, by the monotonic clock, however its output comes."""
    passed, piece_of_a_long_line = True, False
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            raise VendorFailed(BUILD_PAST_ITS_LIMIT)
        if connection.sock is not None:
            connection.sock.settimeout(left)
        line = reply.readline(BUILD_LINE_CAP)
        if not line:
            return passed
        whole = line.endswith(b"\n")
        if not piece_of_a_long_line and whole and line.strip():
            read = object_from(line)
            if read is None:
                raise VendorFailed("a line of Docker's build output isn't a JSON object")
            passed = passed and not {"error", "errorDetail"} & set(read)
        piece_of_a_long_line = not whole


def _tail(reply: IO[bytes], cap: int) -> tuple[bytes, bool]:
    """The end of an exec's two streams together, at most `cap` bytes, and whether there was
    more."""
    kept, cut = b"", False
    while header := reply.read(FRAME.size):
        if len(header) != FRAME.size:
            raise VendorFailed("Docker's exec output ended inside a frame")
        _, size = FRAME.unpack(header)
        kept += reply.read(size)
        if len(kept) > cap:
            kept, cut = kept[-cap:], True
    return kept, cut


def _copy(reply: IO[bytes], into: IO[bytes], cap: int, deadline: float) -> tuple[bytes, bool]:
    """Writes an exec's standard output into `into`: `PastCap` past `cap` bytes, and
    `VendorFailed` past `deadline`, by the monotonic clock. The end of its standard error, at most
    `ERRORS_CAP` bytes, and whether there was more."""
    written, errors, cut = 0, b"", False
    while header := reply.read(FRAME.size):
        if len(header) != FRAME.size:
            raise VendorFailed("Docker's exec output ended inside a frame")
        stream, size = FRAME.unpack(header)
        if stream == STDERR:
            errors, more = _end_of(reply, size, errors, deadline)
            cut = cut or more
        elif stream == STDOUT:
            written += size
            if written > cap:
                # Before the frame is read, so a length Docker declares never sizes a read past
                # the cap.
                raise PastCap(f"the command's output ran past {cap} bytes")
            frame = reply.read(size)
            if len(frame) != size:
                raise VendorFailed("Docker's exec output ended inside a frame")
            into.write(frame)
        else:
            raise VendorFailed("Docker's exec output holds a stream it wasn't asked for")
        if time.monotonic() > deadline:
            raise VendorFailed("the command ran past its time limit")
    return errors, cut


def _end_of(reply: IO[bytes], size: int, kept: bytes, deadline: float) -> tuple[bytes, bool]:
    """`kept` and a frame of `size` bytes read a piece at a time, its end within `ERRORS_CAP`, and
    whether any was left out; `VendorFailed` past `deadline`."""
    cut = False
    while size:
        if time.monotonic() > deadline:
            raise VendorFailed("the command ran past its time limit")
        piece = reply.read(min(size, ERRORS_CAP))
        if not piece:
            raise VendorFailed("Docker's exec output ended inside a frame")
        size -= len(piece)
        kept += piece
        if len(kept) > ERRORS_CAP:
            kept, cut = kept[-ERRORS_CAP:], True
    return kept, cut
