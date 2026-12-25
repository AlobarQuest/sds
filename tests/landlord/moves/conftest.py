"""A takeover's move as its record gives it, and the containers it names on a made-up server: a fake
Docker, and Docker's events as the test gives them. Nothing here is real."""

import json
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from sds.landlord.coolify_labels import APP_LABEL, DATABASE_LABEL, PREVIEW_LABEL
from sds.landlord.hold_moves import MoveHolder
from sds.landlord.launches import KIND_PROBE, LABEL
from sds.landlord.vendors import Container, VendorFailed
from tests.fakes.docker.conftest import FakeDocker
from tests.landlord.conftest import COMMIT, FakeHosting, FakeTokens, Running, running_landlord
from tests.landlord.creates.conftest import HOSTED_LIST, SUBNETS

APP = "newappuuid1"
DATABASE = "newdbuuid1"
SHARED = "coolify"
OURS = "client-a-apps"
# The app's container from before the move, a new one, and the database's.
OLD, NEW, STORE = "0a" * 32, "0b" * 32, "0c" * 32
OLD_NAME, NEW_NAME = f"{APP}-100000000001", f"{APP}-110000000002"


def resource(kind, uuid, **changed):
    given = {"kind": kind, "name": f"shop-{kind}", "uuid": uuid, "leaves": SHARED}
    return given | {"cpu_millicores": 500, "memory_mib": 256} | changed


def move_record(state="moving", **changed):
    return {
        "client": "client-a",
        "app": APP,
        "state": state,
        "list_fingerprint": "1d" * 32,
        "proposal_fingerprint": "2e" * 32,
        "commit": COMMIT,
        "started_at": "2026-12-15T20:00:00+00:00",
        "changed_at": "2026-12-15T20:01:00+00:00",
        "apps_network": OURS,
        "resources": [resource("app", APP), resource("database", DATABASE)],
        "old_containers": [OLD],
        "before": {},
    } | changed


def place_move(state, record, name=None):
    """Puts `record` where a move's record is, since nothing in SDS writes one."""
    folder = state / "moves"
    folder.mkdir(exist_ok=True)
    path = folder / f"{name or '{client}.{app}'.format(**record)}.json"
    path.write_text(record if isinstance(record, str) else json.dumps(record))
    return path


def app_container(container=NEW, name=NEW_NAME, uuid=APP, networks=(SHARED,), **labels):
    given = {APP_LABEL: uuid, PREVIEW_LABEL: "0"} | labels
    return Container(name, given, networks, True, id=container)


def database_container(container=STORE, name=DATABASE, networks=(SHARED,)):
    return Container(name, {DATABASE_LABEL: DATABASE}, networks, True, id=container)


@dataclass
class World:
    """The landlord, its Docker, and what starts there: each of `starts` is run once the look is
    over, and gives the id of the container it started, as Docker's events do."""

    running: Running
    state: Path
    starts: list = field(default_factory=list)
    streams: int = 0
    events_fail: bool = False

    def __post_init__(self):
        docker = self.running.launches.docker
        assert isinstance(docker, FakeDocker)
        self.docker = docker
        self.now = self.running.launches.now
        self.holder = self.restarted()

    def restarted(self):
        """The holder a landlord started now has."""
        served = self.running.served
        return MoveHolder(
            self.state,
            served.clients,
            served.launches,
            self._events,
            lambda: self.now().timestamp(),
        )

    @contextmanager
    def _events(self, seconds):
        self.streams += 1
        if self.events_fail:
            raise VendorFailed("Docker answered 500 to GET /events")
        yield (start() for start in self.starts)

    def place(self, record, name=None):
        return place_move(self.state, record, name)

    def runs(self, *containers):
        for each in containers:
            self.docker.hosted[each.id] = each

    def start(self, container):
        """What starts `container`, to go in `starts`."""

        def started():
            self.runs(container)
            return container.id

        return started

    def hold(self):
        self.holder.hold_on_schedule()
        return self.holder.look()

    def on(self, container):
        return set(self.docker.hosted[container].networks)

    @property
    def wakes(self):
        """The throwaway containers started to have the proxy read Docker."""
        return [name for name, new in self.docker.created if new.labels.get(LABEL) == KIND_PROBE]

    @property
    def served(self):
        """The landlord, with this holder as its own."""
        return replace(self.running.served, moves=self.holder)


@pytest.fixture
def world(tmp_path):
    with running_landlord(tmp_path, FakeTokens(), FakeHosting()) as running:
        (tmp_path / "clients.toml").write_text(HOSTED_LIST)
        made = World(running, tmp_path / "state")
        made.docker.networks_ |= {name: (subnet, {}) for name, subnet in SUBNETS.items()}
        made.docker.networks_[SHARED] = ("10.0.1.0/24", {})
        yield made
