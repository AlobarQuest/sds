"""A made-up server for the kit (`deploy/server/`): a fake Docker, Coolify, and Bitwarden that keep
what the kit makes, so a run can be stopped, gone on with, and run again. The real adapter asks the
fake Coolify, whose replies are Coolify 4.7.13's. Nothing here reaches a server, and every name,
address, and secret is made up."""

import base64
import io
import json
import re
import tempfile
import tomllib
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, field, replace
from functools import partial
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from uuid import uuid4

import pytest
from kit import HeldToken, run
from kit_coolify import KitsCoolify
from kit_derived import Names, read_settings
from kit_instance import stop_switch
from kit_landlord import CHECK_LIST, HEALTHS_ANSWER
from kit_record import NO_BUCKET, RIGHTS
from kit_run import Kit, couldnt_check
from kit_server import Details, Network, Ran, Server
from put_back import ANSWER_OF
from put_back import main as put_back
from wardens_stop import main as wardens_stop

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.client_list import good_clients
from sds.landlord.clients import ListError
from sds.landlord.credential_times import times_beside
from sds.landlord.issue_credential import main as issue_credential
from sds.landlord.vendors import Container, Executed, PathKind, VendorFailed

KIT = Path(__file__).parents[3] / "deploy" / "server"
EXAMPLE = KIT / "server.example.toml"
PROXY = "coolify-proxy"
STATE = "/var/lib/sds-landlord"
CLIENTS_FILE = f"{STATE}/clients.toml"
BUCKETS_FILE = f"{STATE}/buckets.toml"
BUCKETS_CREDENTIAL = "/run/sds/made-up-bucket"
# The landlord's two settings that turn its backups on, which the example leaves out.
BACKUPS = {
    "SDS_LANDLORD_R2_HOST": "made-up.r2.cloudflarestorage.com",
    "SDS_LANDLORD_BACKUP_BUCKETS": BUCKETS_FILE,
}
OPTIONAL_IDS = "".join(
    f'{name} = "00000000-0000-4000-8000-0000000001{number:02}"\n'
    for number, name in enumerate(
        (
            "landlord_heartbeat_address",
            "instance_heartbeat_address",
            "landlord_release_heartbeat_address",
        )
    )
)
BUCKETS = "".join(
    f"""
[backups.{whose}]
bucket = "made-up-{whose}"
access_key_id = "00000000-0000-4000-8000-0000000002{number}1"
secret_access_key = "00000000-0000-4000-8000-0000000002{number}2"
"""
    for number, whose in enumerate(("client", "landlord"))
)
ROOT_OWNER, SDS_OWNER = (0, 0), (10001, 999)
# A made-up value for each secret, by the kit's name for it: letters and digits, as a password is.
SECRETS = {
    name: f"MadeUp{number:020}"
    for number, name in enumerate(
        (
            "coolify_token",
            "github_app_key",
            "instance_token",
            "record_owner_password",
            "record_password",
            "change_manager_credential",
            "client_bucket_access_key_id",
            "client_bucket_secret_access_key",
            "landlord_bucket_access_key_id",
            "landlord_bucket_secret_access_key",
        )
    )
} | {
    "landlord_heartbeat_address": "https://beats.example.test/ping/made-up-landlord",
    "landlord_release_heartbeat_address": "https://beats.example.test/ping/made-up-release",
    "instance_heartbeat_address": "https://beats.example.test/ping/made-up-instance",
}


@dataclass
class Box:
    """A made-up container."""

    image: str
    cpu_millicores: int
    memory_mib: int
    networks: set[str]
    environment: dict[str, str] = field(default_factory=dict)
    hosts: set[str] = field(default_factory=set)
    files: dict[str, tuple[bytes, int, tuple[int, int]]] = field(default_factory=dict)
    folders: set[str] = field(default_factory=set)
    running: bool = True
    # A person stopped it. One that only isn't running keeps failing at its start.
    stopped: bool = False
    least_access: bool = True
    mounts: set[tuple[str, str]] = field(default_factory=set)
    # Its address on each network it was given one on.
    addresses: dict[str, IPv4Address] = field(default_factory=dict)
    # Docker's own for this container alone: one that replaces it has another.
    id: str = field(default_factory=lambda: uuid4().hex)


class FakeServer(Server):
    """The server and its Docker. `changes` holds one line for each thing done that changes
    something; `failing` holds each call that raises, and `not_pulled` each image the registry
    refuses."""

    def __init__(self):
        super().__init__("/made-up.sock")
        self.boxes: dict[str, Box] = {PROXY: Box("proxy", 1, 1, {"coolify"})}
        self.networks_: dict[str, Network] = {}
        self.add_network("coolify", "10.0.1.0/24")
        self.changes: list[str] = []
        self.failing: set[str] = set()
        # What the landlord's health says of the copy of its own state.
        self.states_backup = "passed"
        self.not_pulled: set[str] = set()
        self.images: set[str] = set()
        self.routes = "default via 192.0.2.1 dev eth0\n192.0.2.0/24 dev eth0 scope link\n"
        self.dockers_version = "29.1.3\n"
        # Each of systemd's services and timers that's on, and that runs.
        self.enabled: set[str] = set()
        self.active: set[str] = set()
        # The ranges the firewall's rules are in place for.
        self.rules_for: list[str] = []
        # Each instance network whose record has its roles, and its tables.
        self.roles: set[str] = set()
        self.migrated: set[str] = set()
        # What the running role may do past reading and adding, and whether the record is one
        # release ahead of the instance's image.
        self.rights_beyond: list[str] = []
        self.one_ahead = False
        self.commands: list[tuple[list[str], str | None]] = []
        # Each command run in a container.
        self.executed: list[list[str]] = []
        # What the landlord's command that issues a credential said.
        self.issued_said = ""
        self.coolify: FakeCoolify | None = None
        self.unhealthy: set[str] = set()
        # Whether the landlord's last probe found a rule missing, or couldn't check.
        self.launches_are_refused = False
        # The landlord's own records of what it created.
        self.created: dict[str, dict] = {}
        # What a person puts on the landlord's volumes: the client's bucket, and its credential.
        self.persons_files = {
            BUCKETS_FILE: buckets_table("testclient"),
            BUCKETS_CREDENTIAL: b"made up",
        }

    def add_network(self, name, subnet, labels=None, internal=False, others=None):
        identity = f"{len(self.networks_):064x}"[::-1]
        ranges = () if others is None else (others,)
        self.networks_[name] = Network(name, identity, labels or {}, (subnet,), internal, ranges)

    def _named(self, given):
        """The name of the container that has this name or ID now, as Docker takes either."""
        return next((name for name, box in self.boxes.items() if box.id == given), given)

    def _there(self, given):
        if (name := self._named(given)) not in self.boxes:
            raise VendorFailed("Docker answered 404 to a container's path")
        return name

    def _fail(self, what):
        if what in self.failing:
            raise VendorFailed(f"Docker answered 500 to {what}")

    def every_network(self):
        self._fail("every_network")
        return list(self.networks_.values())

    def make_network(self, name, subnet, labels, *, internal, others=None):
        assert name not in self.networks_
        self.add_network(name, subnet, dict(labels), internal, others)
        self.changes.append(f"network {name}")

    def members(self, network):
        self._fail("members")
        return frozenset(name for name, box in self.boxes.items() if network in box.networks)

    def connect(self, name, network, address=None):
        name = self._there(name)
        if network not in self.networks_:
            raise VendorFailed("Docker answered 404 to POST /networks/connect")
        self.boxes[name].networks.add(network)
        if address is not None:
            self.boxes[name].addresses[network] = address
        self.changes.append(f"connect {name} {network}")

    def disconnect(self, name, network):
        self.boxes[name].networks.remove(network)
        self.boxes[name].addresses.pop(network, None)
        self.changes.append(f"disconnect {name} {network}")

    def subnet_of(self, network):
        return IPv4Network(self.networks_[network].subnets[0])

    def inspect(self, name):
        name = self._named(name)
        box = self.boxes.get(name)
        return None if box is None else Container(name, {}, tuple(box.networks), box.running)

    def attached(self, network):
        return sorted(name for name, box in self.boxes.items() if network in box.networks)

    def named(self, prefix):
        return sorted(name for name in self.boxes if name.startswith(prefix))

    def details(self, name):
        name = self._named(name)
        box = self.boxes.get(name)
        if box is None:
            return None
        return Details(
            name,
            box.id,
            box.image,
            box.cpu_millicores,
            box.memory_mib,
            dict(box.environment),
            frozenset(box.hosts),
            frozenset(box.networks),
            box.running,
            box.least_access,
            frozenset(box.mounts),
            box.stopped,
        )

    def address_on(self, name, network):
        found = self.networks_.get(network)
        if name not in self.boxes or network not in self.boxes[name].networks or found is None:
            return None
        picked = IPv4Address(found.subnets[0].split("/")[0]) + 2
        return self.boxes[name].addresses.get(network, picked)

    def restart(self, name):
        name = self._there(name)
        self._fail("restart")
        self._fail(f"restart {name}")
        self.boxes[name].running = True
        self.changes.append(f"restart {name}")

    def kind(self, name, path):
        box = self.boxes.get(self._named(name))
        if box is None:
            return None
        if path in box.folders:
            return PathKind.FOLDER
        return PathKind.FILE if path in box.files else None

    def read_file(self, name, path):
        self._fail(f"read {path}")
        box = self.boxes.get(self._named(name))
        found = None if box is None else box.files.get(path)
        return None if found is None else found[0]

    def owner(self, name, folder):
        self._there(name)
        return SDS_OWNER if folder in {"/run/sds", "/var/lib/sds-landlord"} else ROOT_OWNER

    def write_file(self, name, folder, file, data, mode, owner):
        name = self._there(name)
        self._fail(f"write {folder}/{file}")
        self.boxes[name].files[f"{folder}/{file}"] = (data, mode, owner)
        self.changes.append(f"write {name} {folder}/{file}")

    def execute(self, name, command, folder, timeout, cap):
        box = self.boxes[self._there(name)]
        if not box.running:
            raise VendorFailed("Docker answered 409 to POST /containers/exec")
        self.executed.append(list(command))
        match list(command):
            case ["sh", "-c", ready] if "pg_isready" in ready:
                code = 0
            case [_, "-c", script, _, asked] if script == HEALTHS_ANSWER:
                self._fail("health")
                said = self._lists_answer(box) if asked == "list" else f"{self.states_backup}\n"
                return Executed(0, said.encode(), False)
            case [_, "-c", script, client] if script == NO_BUCKET:
                self._fail("buckets")
                return Executed(0, self._no_bucket(box, client).encode(), False)
            case [_, "-c", _, address]:
                code = 1 if name in self.unhealthy else 0
                assert address.startswith("http://127.0.0.1:")
                if address.endswith(":8080/health/ready"):
                    code = 0 if self.launches_are_refused is False else 1
            case ["mkdir", "-m", "0700", made]:
                box.folders.add(made)
                self.changes.append(f"mkdir {name} {made}")
                code = 0
            case ["rm", "-f", "--", removed]:
                self._fail("rm")
                box.files.pop(removed, None)
                code = 0
            case [_, "-m", "sds.landlord.issue_credential", *given]:
                self._fail("issue credential")
                return self._issue(box, given)
            case other:
                raise AssertionError(f"a command the fake doesn't know: {other}")
        return Executed(code, b"", False)

    def _lists_answer(self, box):
        """What the landlord's health says of the list in place."""
        try:
            good_clients(box.files.get(CLIENTS_FILE, (b"",))[0], self.created, ())
        except ListError:
            return "failed\n"
        return "passed\n"

    def _no_bucket(self, box, client):
        """What the landlord's own readers say of the client's bucket."""
        answer, reason = self._bucket_found(box, client)
        return json.dumps({"answer": answer, "reason": reason}) + "\n"

    def _bucket_found(self, box, client):
        path = box.environment.get("SDS_LANDLORD_BACKUP_BUCKETS")
        if not path:
            return "failed", "the landlord has no backups set"
        held = box.files.get(path)
        if held is None:
            return "failed", "the buckets file isn't there"
        if b"[clients." not in held[0]:
            return "couldn't check", "the buckets file can't be read: TOMLDecodeError"
        if f"[clients.{client}]".encode() not in held[0]:
            return "failed", "the buckets file gives the client no bucket"
        credential = box.files.get(tomllib.loads(held[0].decode())["clients"][client]["credential"])
        if credential is None:
            return "failed", "the client's R2 credential isn't there"
        if credential[1:] != (0o400, SDS_OWNER):
            return "couldn't check", "the client's R2 credential couldn't be read"
        return "passed", ""

    def _issue(self, box, given):
        """The landlord's own command, run on the container's files."""
        paths = dict(zip(given[::2], given[1::2], strict=True))
        kept = (paths["--hashes"], str(times_beside(Path(paths["--hashes"]))), paths["--to"])
        with tempfile.TemporaryDirectory() as folder:
            for path in kept:
                if path in box.files:
                    data, mode, _ = box.files[path]
                    (Path(folder) / Path(path).name).write_bytes(data)
                    (Path(folder) / Path(path).name).chmod(mode)
            here = [str(Path(folder) / Path(each).name) if each in kept else each for each in given]
            said = io.StringIO()
            with redirect_stdout(said), redirect_stderr(said):
                code = issue_credential(here)
            for path in kept:
                if (written := Path(folder) / Path(path).name).exists():
                    mode = written.stat().st_mode & 0o777
                    box.files[path] = (written.read_bytes(), mode, SDS_OWNER)
        self.changes.append("issue credential")
        self.issued_said += said.getvalue()
        return Executed(code, said.getvalue().encode(), False)

    def run(self, command, given=None):
        self.commands.append((list(command), given))
        match command:
            case ["ip", *_]:
                return Ran(1 if "ip" in self.failing else 0, self.routes)
            case ["docker", "version", *_]:
                return Ran(1 if "version" in self.failing else 0, self.dockers_version)
            case ["docker", "image", "inspect", image]:
                return Ran(0 if image in self.images else 1, "")
            case ["docker", "pull", "--quiet", image]:
                if image in self.not_pulled:
                    return Ran(1, "")
                self.images.add(image)
                self.changes.append(f"pull {image}")
                return Ran(0, "")
            case ["systemctl", "is-enabled", _, name]:
                return Ran(0 if name in self.enabled else 1, "")
            case ["systemctl", "is-active", _, name]:
                return Ran(0 if name in self.active else 3, "")
            case ["systemctl", what, *names]:
                self.active |= set(names) if what == "restart" else set()
                self.enabled |= set(names) if what == "enable" else set()
                self.changes.append(" ".join(["systemctl", what, *names]))
                return Ran(0, "")
            case ["bash", script, *ranges]:
                assert Path(script).is_file()
                return self._firewall(ranges)
            case ["docker", "exec", "-i", name, _, "-m", "sds.landlord.change_list"]:
                return self._change_list(name, (given or "").encode())
            case ["docker", "exec", "-i", _, _, "-c", script, _, served] if script == CHECK_LIST:
                return self._check_list((given or "").encode(), json.loads(served))
            case ["docker", "exec", "-i", name, "sh", "-c", _]:
                return self._psql(name, given or "")
            case ["docker", "exec", "-i", name, _, "-", *arguments]:
                return self._ask_change_manager(name, arguments)
            case ["docker", "run", *_, "-c", script, "--settings", _]:
                assert script == RIGHTS
                return self._rights()
            case ["docker", "run", _, _, "--network", network, *_]:
                return self._migrate(network)
        raise AssertionError(f"a command the fake doesn't know: {command}")

    def _change_list(self, name, given):
        """The landlord's own check of a new list, beside its records of what it created."""
        if (checked := self._check_list(given)).code:
            return checked
        self.boxes[name].files[CLIENTS_FILE] = (given, 0o600, SDS_OWNER)
        self.changes.append(f"change list {name}")
        return Ran(0, '{"answer": "passed"}\n')

    def _check_list(self, given, served=()):
        try:
            good_clients(given, self.created, served)
        except ListError as error:
            return Ran(1, json.dumps({"answer": "failed", "problems": error.problems}) + "\n")
        return Ran(0, '{"answer": "passed"}\n')

    def _firewall(self, ranges):
        if "firewall" in self.failing:
            return Ran(1, '{"answer": "failed", "reason": "iptables refused a rule"}\n')
        changed, self.rules_for = self.rules_for != ranges, ranges
        if changed:
            self.changes.append("firewall rule")
        return Ran(0, json.dumps({"changed": changed, "answer": "passed"}) + "\n")

    def _psql(self, name, sql):
        [network] = self.boxes[name].networks
        if "has_table_privilege" in sql:
            return Ran(0, "1\n" if network in self.migrated else "0\n")
        if "CREATE" in sql:
            self.roles.add(network)
            self.changes.append("roles")
            return Ran(0, "")
        return Ran(0, "role\nrole\ndatabase\n" if network in self.roles else "")

    def _migrate(self, network):
        if "migrate" in self.failing:
            return Ran(3, "")
        self.migrated.add(network)
        self.changes.append("migrate")
        return Ran(1 if self.rights_beyond else 0, "")

    def _rights(self):
        if "rights" in self.failing:
            return Ran(3, "")
        said = {"rights": self.rights_beyond, "one_ahead": self.one_ahead}
        return Ran(0, json.dumps(said) + "\n")

    def _ask_change_manager(self, instance, arguments):
        given = dict(zip(arguments[::2], arguments[1::2], strict=True))
        if "ask" in self.failing:
            return Ran(2, '{"answer": "refused", "reason": "over_share"}\n')
        assert self.coolify is not None
        self.coolify.landlord_creates_change_manager(instance.removesuffix("-instance"), given)
        return Ran(0, '{"answer": "created", "reason": ""}\n')


class FakeCoolify:
    """Coolify 4.7.13's API, as the sender the outbound guard sends through. A deploy makes a new
    container, with none of the last one's files and on its destination's network alone. While
    `slow`, a deploy is taken and no container shows."""

    def __init__(self, server, host="coolify.example.test"):
        self.server, self.host = server, host
        server.coolify = self
        self.projects: dict[str, str] = {}
        self.resources: dict[str, dict] = {}
        self.destinations = {"coolify": "destination0"}
        self.slow = False
        self.sent: list[tuple[str, str, dict]] = []
        self.deploys = 0
        self.made = 0
        # Whether it gives a service's container what its compose file says of its access.
        self.keeps_the_least_access = True
        self.mounts_besides = set()

    def person_adds_destinations(self, client="testclient"):
        names = Names(client)
        for name in (names.apps_network, names.instance_network):
            self.destinations[name] = f"destination-{name}"

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        assert headers["Authorization"] == f"Bearer {SECRETS['coolify_token']}"
        path, _, query = url.removeprefix(f"https://{self.host}/api/v1").partition("?")
        given = json.loads(body) if body else {}
        self.sent.append((method, path, given))
        if method == "GET" and re.search(r"/(deploy|start|stop|restart)$", path):
            return Reply(405, b"{}")
        if method == "GET":
            return Reply(200, json.dumps(self._read(path)).encode())
        self.server.changes.append(f"{method} {path}")
        status, reply = self._changed(method, path, query, given)
        return Reply(status, json.dumps(reply).encode())

    def _read(self, path):
        if path == "/projects":
            return [{"uuid": uuid, "name": name} for name, uuid in self.projects.items()]
        if path.startswith("/servers/"):
            return [{"uuid": u, "name": n, "network": n} for n, u in self.destinations.items()]
        project = path.split("/")[2]
        listed: dict = {"applications": [], "postgresqls": [], "services": []}
        for uuid, each in self.resources.items():
            if each["project_uuid"] == project:
                listed[each["kind"]].append({"uuid": uuid, "name": each["name"]})
        return listed

    def _changed(self, method, path, query, given):
        kinds = {
            "/services": "services",
            "/databases/postgresql": "postgresqls",
            "/applications/dockerimage": "applications",
        }
        if path == "/projects":
            uuid = self.projects[given["name"]] = f"project{len(self.projects) + 1}"
            return 201, {"uuid": uuid}
        if path in kinds:
            return 201, {"uuid": self._make(kinds[path], given)}
        if path == "/deploy":
            uuid = query.removeprefix("uuid=")
            self._deploy(uuid)
            return 200, {"deployments": [{"resource_uuid": uuid, "deployment_uuid": "made-up"}]}
        _, _, uuid, *rest = path.split("/")
        if rest == ["envs", "bulk"]:
            self.resources[uuid]["env"] = {e["key"]: e["value"] for e in given["data"]}
            return 201, given["data"]
        if rest == ["start"]:
            self._deploy(uuid)
        elif rest == ["stop"]:
            assert query == "docker_cleanup=false"
            del self.server.boxes[f"landlord-{uuid}"]
        else:
            assert method == "PATCH"
            self.resources[uuid] |= given
        return 200, {"uuid": uuid, "message": "made up"}

    def _make(self, kind, given):
        if "docker_registry_image_tag" in given:
            assert re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", given["docker_registry_image_tag"])
        self.made += 1
        uuid = f"made{self.made}"
        self.resources[uuid] = given | {"kind": kind}
        if given["instant_deploy"]:
            self._deploy(uuid)
        return uuid

    def _deploy(self, uuid):
        self.deploys += 1
        if self.slow:
            return
        each = self.resources[uuid]
        if each["kind"] == "services":
            env = each["env"]
            compose = base64.b64decode(each["docker_compose_raw"]).decode()
            image = f"{env['SDS_LANDLORD_IMAGE_NAME']}@sha256:{env['SDS_LANDLORD_IMAGE_SHA256']}"
            assert "SDS_LANDLORD_IMAGE_SHA256" in compose
            own = {k: v for k, v in env.items() if f"      {k}:" in compose}
            cpus, memory = env["SDS_LANDLORD_CPUS"], env["SDS_LANDLORD_MEMORY"]
            box = Box(image, *_limits(cpus, memory), {uuid}, own)
            box.least_access = self.keeps_the_least_access and "    read_only: true\n" in compose
            mounted = re.findall(r"^      - ([\w./-]+):(/\S+)$", compose, re.MULTILINE)
            box.mounts = {(f if f.startswith("/") else "volume", at) for f, at in mounted}
            box.mounts |= self.mounts_besides
            # Its two volumes outlive the container.
            placed = {at: (d, 0o400, SDS_OWNER) for at, d in self.server.persons_files.items()}
            each.setdefault("volume", (placed, set()))
            box.files, box.folders = each["volume"]
            box.files = {
                k: v for k, v in box.files.items() if k.startswith(("/var/lib", "/run/sds"))
            }
            each["volume"] = (box.files, box.folders)
            self.server.boxes[f"landlord-{uuid}"] = box
            return
        limits = _limits(each["limits_cpus"], each["limits_memory"])
        network = {uuid: name for name, uuid in self.destinations.items()}[each["destination_uuid"]]
        if each["kind"] == "postgresqls":
            self.server.boxes.setdefault(uuid, Box(each["image"], *limits, {network}))
            return
        name = each.get("custom_internal_name") or f"{uuid}-20261222T{self.deploys:06}"
        for old in [n for n in self.server.boxes if n == name or n.startswith(f"{uuid}-")]:
            del self.server.boxes[old]
        image = f"{each['docker_registry_image_name']}@sha256:{each['docker_registry_image_tag']}"
        box = self.server.boxes[name] = Box(image, *limits, {network})
        box.hosts = set(re.findall(r"--add-host (\S+)", each.get("custom_docker_run_options", "")))

    def landlord_creates_change_manager(self, client, given):
        """What the landlord does with the instance's ask, on its own list."""
        [landlord] = self.server.named("landlord-")
        files = self.server.boxes[landlord].files
        listed = tomllib.loads(files["/var/lib/sds-landlord/clients.toml"][0].decode())
        hosting = listed["clients"][client]["hosting"]
        name = Names(client).change_manager
        if any(each["name"] == name for each in self.resources.values()):
            return
        assert given["--network"] == hosting["instance_network"]
        image, _, digest = hosting["change_manager_image"].partition("@sha256:")
        self.server.changes.append("landlord creates change manager")
        self._make(
            "applications",
            {
                "name": name,
                "project_uuid": hosting["project"],
                "destination_uuid": hosting["instance_destination"],
                "docker_registry_image_name": image,
                "docker_registry_image_tag": digest,
                "limits_cpus": f"{int(given['--cpu-millicores']) / 1000:g}",
                "limits_memory": f"{given['--memory-mib']}m",
                "custom_docker_run_options": self._change_managers_hosts(landlord, client),
                "instant_deploy": True,
            },
        )

    def _change_managers_hosts(self, landlord, client):
        """The entries the landlord gives a Change Manager, from its own settings."""
        served = json.loads(self.server.boxes[landlord].environment["SDS_LANDLORD_SERVED_HERE"])
        network = self.server.networks_[Names(client).instance_network]
        address = IPv4Network(network.subnets[0]).broadcast_address - 1
        return " ".join(f"--add-host {name}:{address}" for name in served)


def buckets_table(client):
    """The landlord's buckets file, giving `client` one."""
    lines = (f"[clients.{client}]", 'bucket = "made-up"', f'credential = "{BUCKETS_CREDENTIAL}"')
    return "\n".join((*lines, "")).encode()


def _limits(cpus, memory):
    return round(float(cpus) * 1000), int(memory.removesuffix("m"))


@dataclass
class FakeBitwarden:
    """Holds each secret by the kit's name for it, and keeps the name of each one it was asked for.
    `reason` is why it gives none, while it can't be reached."""

    held: dict[str, str] = field(default_factory=lambda: dict(SECRETS))
    asked: list[str] = field(default_factory=list)
    reason: str = ""

    def read(self, settings, names):
        self.asked += names
        if self.reason:
            raise couldnt_check(self.reason)
        return {name: SecretValue(self.held[name]) for name in names}


@dataclass
class World:
    """One server and what's on it, across the kit's runs."""

    server: FakeServer
    coolify: FakeCoolify
    kit: Kit
    capsys: pytest.CaptureFixture
    bitwarden: FakeBitwarden = field(default_factory=FakeBitwarden)
    # Each other client's, on the same server.
    others: list["World"] = field(default_factory=list)

    def run(self):
        """One run of the kit: its exit code, its lines, and what it changed on the server."""
        self.server.changes.clear()
        self.capsys.readouterr()
        code = run(self.fresh())
        lines = [json.loads(line) for line in self.capsys.readouterr().out.splitlines()]
        return code, lines, list(self.server.changes)

    def person_says(self, word):
        """What a person's `stop` or `clear` does; its exit code."""
        self.capsys.readouterr()
        code = wardens_stop([word, self.kit.settings.name], self.server, self.kit.root, user=0)
        self.said = json.loads(self.capsys.readouterr().out.splitlines()[-1])
        return code

    def put_back(self, *arguments, limit=60.0):
        """One put-back pass, or the command `arguments` give: its exit code, its line, and what it
        changed on the server."""
        code, [line], changes = self.passes(
            *(arguments or [str(self.kit.settings.file)]), limit=limit
        )
        return code, line, changes

    def passes(self, *arguments, limit=60.0, between=0):
        """As `put_back`, with each line: `--all` gives one for each client."""
        kits = {each.kit.settings.name: each for each in self.others}
        self.server.changes.clear()
        self.capsys.readouterr()
        act = partial(
            put_back,
            kit_for=lambda settings: kits.get(settings.name, self).fresh(),
            user=lambda: 0,
            lock=self.kit.root / "sds-kit.lock",
            root=self.kit.root,
            limit=limit,
            wait=0,
            between=between,
        )

        def a_pass(client, file):
            """In this process, where the made-up server is."""
            return ANSWER_OF[act([str(file), "--client", client])]

        code = act(list(arguments), a_pass=a_pass)
        lines = [json.loads(line) for line in self.capsys.readouterr().out.splitlines()]
        return code, lines, list(self.server.changes)

    def fresh_switch(self):
        return stop_switch(self.fresh())

    def held(self, name):
        """The uuid of each resource Coolify holds as `name` for this client or the landlord."""
        ours = (Names(self.kit.settings.name).project, "sds-landlord")
        projects = {self.coolify.projects.get(each) for each in ours}
        resources = self.coolify.resources.items()
        return [u for u, r in resources if r["name"] == name and r["project_uuid"] in projects]

    def redeploy(self, name):
        """Coolify replaces the container of the resource `name`, which then keeps failing at its
        start until it has its files."""
        [app] = self.held(name)
        self.coolify._deploy(app)
        ours = (name, app, f"landlord-{app}")
        boxes = self.server.boxes
        [container] = [n for n in boxes if n in ours or n.startswith(f"{app}-")]
        self.server.boxes[container].running = name == "sds-landlord"
        return self.server.boxes[container]

    def fresh(self):
        """The kit as a new process has it: nothing kept from the last run."""
        return replace(
            self.kit,
            secrets={},
            project="",
            destinations={},
            landlord="",
            record="",
            others=(),
            left="",
        )


def world_for(tmp_path, capsys, settings_path=EXAMPLE, server=None, coolify=None):
    """A client's settings on a made-up server: a new one, or the one that's given."""
    settings, bitwarden = read_settings(settings_path), FakeBitwarden()
    settings = replace(settings, landlord={**settings.landlord, **BACKUPS})
    server = server or FakeServer()
    coolify = coolify or FakeCoolify(server)
    clock = [0.0]

    def sleep(seconds):
        clock[0] += seconds

    outbound = Outbound(coolify, sleep=sleep)
    host = settings.coolify["host"]
    root = tmp_path / "root"
    (root / "var/run").mkdir(parents=True, exist_ok=True)
    (root / "var/run/docker.sock").touch()
    kit = Kit(
        settings,
        server,
        coolify_with=lambda token: KitsCoolify(host, HeldToken(token), outbound),
        read_secrets=bitwarden.read,
        root=root,
        sleep=sleep,
        now=lambda: clock[0],
    )
    return World(server, coolify, kit, capsys, bitwarden)


@pytest.fixture
def world(tmp_path, capsys):
    """A server the kit hasn't run on, where a person has done their part in Coolify."""
    made = world_for(tmp_path, capsys)
    made.coolify.person_adds_destinations()
    return made


@pytest.fixture
def whole(tmp_path, capsys, changed_settings):
    """A server the kit has run on with every optional setting given, where a person has cleared the
    Warden's stop."""
    made = world_for(tmp_path, capsys, changed_settings(optional=True))
    made.coolify.person_adds_destinations()
    made.server.persons_files = {}
    assert made.run()[0] == 0
    assert made.person_says("clear") == 0
    assert made.run()[2] == []
    made.bitwarden.asked.clear()
    return made


@pytest.fixture
def changed_settings(tmp_path):
    """The example's settings file, with backups on and each text in `changes` replaced. With
    `optional`, it gives every optional Bitwarden ID and both buckets too."""

    def write(*changes, optional=False):
        backups = "".join(f'{name} = "{value}"\n' for name, value in BACKUPS.items())
        text = EXAMPLE.read_text().replace("[landlord]\n", f"[landlord]\n{backups}")
        if optional:
            text = text.replace("[secrets]\n", f"[secrets]\n{OPTIONAL_IDS}") + BUCKETS
        for old, new in changes:
            assert old in text, old
            text = text.replace(old, new)
        path = tmp_path / "server.toml"
        path.write_text(text)
        return path

    return write
