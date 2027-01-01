"""An app that already runs, with its database, and the command that moves it and puts it back: the
landlord's own adapter over a fake Coolify that deploys, a fake Docker, and the landlord's holder,
which looks each time the command waits. Nothing here is real."""

import json
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Reply
from sds.instance.places import WARDENS_STOP_FILE
from sds.landlord.approval_file import approval_from
from sds.landlord.coolify import Coolify
from sds.landlord.coolify_labels import APP_LABEL, DATABASE_LABEL, PREVIEW_LABEL
from sds.landlord.move_app import CHECKS, MOVE, PUT_BACK, SHOW, answered, move, show_the_move
from sds.landlord.move_steps import MoveSteps
from sds.landlord.pace import Pace
from sds.landlord.put_back_app import put_back
from sds.landlord.take_over_list import take_over_list
from sds.landlord.take_over_refusals import standing_here
from sds.landlord.vendors import Container, NewContainer
from tests.fakes.docker.conftest import FakeContainer, FakeDocker
from tests.landlord.conftest import (
    COMMIT,
    FakeTokens,
    Placed,
    Running,
    json_reply,
    outbound,
    running_landlord,
)
from tests.landlord.creates.conftest import HOSTED_LIST, SUBNETS
from tests.landlord.moves.conftest import World
from tests.landlord.take_over.conftest import (
    APP,
    APPS,
    DATABASE,
    DATABASES,
    HOST,
    SECRET,
    coolifys_replies,
)

SHARED, OURS = "coolify", "client-a-apps"
OLD, STORE = "0a" * 32, "0c" * 32
PIN = "HEAD"
APPS_NAME, DATABASES_NAME = "shop-web", "shop-data"
DEPLOYMENTS = f"/api/v1/deployments/applications/{APP}"
SITES = ("shop.example.test", "www.shop.example.test")
LISTED = HOSTED_LIST.replace(
    'apps = ["web-a.example.test"]', f"apps = {json.dumps(['web-a.example.test', *SITES])}"
).replace(
    "[clients.client-a.apps]",
    '[clients.client-a.repositories.shop]\nrepository = "made-up-owner/shop"\n'
    "installation = 101\n\n[clients.client-a.apps]",
)
SETUP = {
    "git_commit_sha": PIN,
    "limits_cpus": "0.5",
    "limits_memory": "256m",
    "health_check_enabled": True,
    "health_check_type": "http",
    "health_check_path": "/health",
    "health_check_return_code": 200,
    "ports_mappings": None,
    "custom_network_aliases": None,
    "custom_docker_run_options": None,
    "settings": {
        "is_preview_deployments_enabled": False,
        "is_auto_deploy_enabled": False,
        "is_consistent_container_name_enabled": False,
        "custom_container_name_prefix": None,
    },
}
DATABASES_SETUP = {
    "limits_cpus": "0.5",
    "limits_memory": "256m",
    "is_public": False,
    "ports_mappings": None,
}


class Killed(BaseException):
    """The command's process is killed here."""


class ServersDocker(FakeDocker):
    """The fake Docker, on which nothing here may copy a database."""

    def create_proof(self, name, new):
        raise AssertionError("a move makes no copy of a database")


@dataclass
class Hand:
    """What the command did, in order, each act and each write once it's done; and after how many
    of them it's killed. What the landlord's holder does isn't the command's, so it isn't here."""

    did: list[tuple] = field(default_factory=list)
    killed_after: int | None = None
    is_the_commands: bool = True

    def does(self, *act):
        if not self.is_the_commands:
            return
        self.did.append(act)
        if self.killed_after is not None:
            self.killed_after -= 1
            if self.killed_after == 0:
                self.killed_after = None
                raise Killed


class Deploying:
    """Coolify, which deploys as 4.7.13 does: a new container starts on the shared network while
    the old one still runs, and once it's healthy the old one goes. One that isn't goes itself."""

    def __init__(self, docker: FakeDocker, hand: Hand):
        self.docker, self.hand = docker, hand
        self.replies = coolifys_replies()
        self.replies[APPS] |= json.loads(json.dumps(SETUP))
        self.replies[DATABASES] |= DATABASES_SETUP
        self.sent: list[tuple[str, str]] = []
        self.statuses: list[str] = []
        self.deployed: list[str] = []
        self.new: str | None = None
        self.healthy = True
        self.stuck = False

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        path = urlsplit(url).path
        self.sent.append((method, path))
        if path == "/api/v1/version":
            return Reply(200, b"4.7.13")
        if (method, path) == ("PATCH", APPS):
            given = json.loads(body or b"")
            self.replies[APPS] |= given
            self.hand.does("pin", given["git_commit_sha"])
            return json_reply(200, {"uuid": APP})
        if (method, path) == ("POST", "/api/v1/deploy"):
            self._deploy()
            return json_reply(
                200, {"deployments": [{"resource_uuid": APP, "deployment_uuid": "made-up"}]}
            )
        assert method == "GET", f"{method} {path} isn't one the command may send"
        if path == DEPLOYMENTS:
            newest_first = [{"status": each, "logs": SECRET} for each in reversed(self.statuses)]
            return json_reply(200, {"count": len(newest_first), "deployments": newest_first})
        given = self.replies.get(path)
        return json_reply(404, {"message": SECRET}) if given is None else json_reply(200, given)

    def _deploy(self):
        if "queued" not in self.statuses and "in_progress" not in self.statuses:
            self.statuses.append("queued")
            self.deployed.append(self.replies[APPS]["git_commit_sha"])
        self.hand.does("deploy", self.replies[APPS]["git_commit_sha"])

    def goes_on(self):
        """The next thing the deployment under way does, if there's one."""
        if self.stuck or not self.statuses:
            return
        if self.statuses[-1] == "queued":
            self.statuses[-1] = "in_progress"
            at = len(self.deployed)
            self.new = f"{at:064x}"
            self.docker.hosted[self.new] = app_container(
                self.new, f"{APP}-20261215T21000{at}", self.deployed[-1]
            )
            self.docker.standing[self.new] = {"health": "starting"}
        elif self.statuses[-1] == "in_progress":
            hosted = self.docker.hosted.items()
            running = [i for i, each in hosted if each.labels.get(APP_LABEL) == APP]
            gone = [i for i in running if (i != self.new) is self.healthy]
            for each in gone:
                del self.docker.hosted[each]
            self.docker.standing.pop(str(self.new), None)
            self.statuses[-1] = "finished" if self.healthy else "failed"


def app_container(container=OLD, name=f"{APP}-20261215T200000", commit=COMMIT):
    labels = {APP_LABEL: APP, PREVIEW_LABEL: "0", "traefik.http.routers.shop.rule": f"{SITES}"}
    return Container(name, labels, (SHARED,), True, f"{APP}:{commit}", container)


@dataclass
class Site:
    """The app's public addresses: one answers with `status`, and the other redirects to it."""

    status: int = 200
    asked: list[str] = field(default_factory=list)

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.asked.append(url)
        assert (method, body or b"") == ("GET", b"")
        if urlsplit(url).hostname == SITES[1]:
            return Reply(302, b"", f"https://{SITES[0]}{urlsplit(url).path}")
        return Reply(self.status, b"")


@dataclass
class Moving:
    """The landlord's server, with the command to run on it. `world` holds the networks as the
    landlord's own process does."""

    running: Running
    state: Path
    hand: Hand
    coolify: Deploying
    world: World
    docker: ServersDocker
    site: Site = field(default_factory=Site)
    # Who's connected to the database beside the app.
    connected: list[str] = field(default_factory=lambda: ["127.0.0.1"])
    # Whether the landlord's own process runs, which holds the networks.
    holds: bool = True
    approved: dict[str, Any] = field(default_factory=dict)
    # Done once at the next wait.
    then: list = field(default_factory=list)

    @property
    def steps(self):
        clock = self.running.launches.now
        pace = Pace(lambda: clock().timestamp(), self._waits)
        return MoveSteps(self.landlord, self.docker, outbound(self.site), self.state, pace)

    @property
    def landlord(self):
        return self.running.served

    def _waits(self, seconds):
        self.running.launches.now.move(seconds)
        self.hand.is_the_commands = False
        try:
            if self.then:
                self.then.pop(0)()
            self.coolify.goes_on()
            if self.holds:
                self.world.hold()
        finally:
            self.hand.is_the_commands = True

    def _run(self, what, act):
        return answered(self.steps, CHECKS[what], act, only_reads=what == SHOW)

    def move(self, **changed):
        approval = approval_from(json.dumps(self.approved | changed).encode())
        return self._run(MOVE, lambda steps: move(steps, approval))

    def put_back(self, client="client-a", app=APP, not_onboarded=True):
        return self._run(PUT_BACK, lambda steps: put_back(steps, client, app, not_onboarded))

    def show(self, client="client-a", app=APP):
        return self._run(SHOW, lambda steps: show_the_move(steps, client, app))

    def moved(self):
        """The same, once the app has moved."""
        result = self.move()
        assert result.answer is Answer.PASSED, result.reason
        self.hand.did.clear()
        return self

    def refused(self, **changed):
        """The reason of a move that was refused, with nothing changed anywhere."""
        before = self.everything()
        result = self.move(**changed)
        assert result.answer is Answer.FAILED
        assert result.reason.startswith("refused, and nothing is changed"), result.reason
        assert self.everything() == before
        assert self.hand.did == []
        return result.reason

    def everything(self):
        records = {
            str(path): path.read_bytes()
            for folder in ("moves", "created", "take-overs")
            for path in (self.state / folder).glob("*.json")
        }
        return records, dict(self.docker.hosted), json.dumps(self.coolify.replies)

    def says(self, text):
        """Puts the Warden's stop of the client at `text`, or takes it away."""
        path = self.docker.containers_["client-a-instance"].root / str(WARDENS_STOP_FILE)[1:]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        if text is not None:
            path.write_text(text)

    def record(self):
        return json.loads((self.state / "moves" / f"client-a.{APP}.json").read_text())

    def created(self):
        return {
            path.stem: json.loads(path.read_text())
            for path in (self.state / "created").glob("*.json")
        }

    def runs_as(self, container, **changed):
        """Changes how Docker gives the container."""
        self.docker.hosted[container] = replace(self.docker.hosted[container], **changed)

    def runs_beside(self, name="other-app", container="0d" * 32, labels=None, **stands):
        """Another container on the shared network."""
        beside = Container(name, labels or {}, (SHARED,), True, "made-up:1", container)
        self.docker.hosted[container] = beside
        self.docker.standing[container] = stands
        return container

    @property
    def apps(self):
        """The networks of each of the app's running containers."""
        hosted = self.docker.hosted.values()
        return [each.networks for each in hosted if each.labels.get(APP_LABEL) == APP]

    @property
    def apps_addresses(self):
        on_them = [*self.docker.members(SHARED).items(), *self.docker.members(OURS).items()]
        return [str(at) for i, at in on_them if self.docker.hosted[i].labels.get(APP_LABEL) == APP]

    @property
    def databases(self):
        return set(self.docker.hosted[STORE].networks)

    def keep_the_list(self, **changed):
        """Keeps the takeover's list as `take_over` does, and approves it."""
        asked = approval_from(json.dumps(self.approved).encode()).asked
        listed = take_over_list(
            self.landlord, self.docker, asked, standing_here(self.landlord, self.docker, asked)
        )
        record = {
            "client": "client-a",
            "app": APP,
            "answer": "passed",
            "list": listed.content,
            "fingerprint": listed.fingerprint,
            "proofs": [{"database": DATABASE, "answer": "passed"}],
        }
        journal = self.landlord.launches.journal
        journal.write_take_over("client-a", APP, record | changed)
        self.approved["list_fingerprint"] = listed.fingerprint


def _answers_queries(moving):
    """What the database's server answers to each of the landlord's queries."""

    def ran(root, arguments):
        told = " ".join(arguments)
        if "pg_stat_activity" in told:
            return 0, json.dumps([*moving.apps_addresses, *moving.connected]).encode()
        if "datistemplate" in told:
            return 0, json.dumps([]).encode()
        return 0, json.dumps({"version": "16.4", "bytes": 1, "roles": ["shop"]}).encode()

    return ran


def _done_by(hand, monkeypatch, target, name, act):
    """Has `hand` note each call of `target`'s method `name` once it's done, as `act` says it."""
    does = getattr(target, name)

    def noted(*given, **named):
        done = does(*given, **named)
        hand.does(*act(*given))
        return done

    monkeypatch.setattr(target, name, noted)


@contextmanager
def moving_landlord(folder, monkeypatch):
    folder.mkdir(exist_ok=True)
    docker = ServersDocker(folder / "docker")
    hand = Hand()
    coolify = Deploying(docker, hand)
    hosting: Any = Coolify(HOST, Placed("made-up-coolify-token"), outbound(coolify))
    with running_landlord(folder, FakeTokens(), hosting) as running:
        (folder / "clients.toml").write_text(LISTED)
        journal = running.launches.journal
        object.__setattr__(running.launches, "docker", docker)
        docker.networks_ |= {name: (subnet, {}) for name, subnet in SUBNETS.items()}
        docker.networks_[SHARED] = ("10.0.1.0/24", {})
        instance = NewContainer("made-up", (), {}, "client-a-instance", 1, 1, "/")
        docker.containers_["client-a-instance"] = FakeContainer(
            instance, folder / "instance", ["client-a-instance"], started=True
        )
        docker.hosted[OLD] = app_container()
        docker.hosted[STORE] = Container(
            DATABASE, {DATABASE_LABEL: DATABASE}, (SHARED,), True, "made-up-postgres", STORE
        )
        moving = Moving(
            running, folder / "state", hand, coolify, World(running, folder / "state"), docker
        )
        docker.programs["sh"] = _answers_queries(moving)
        docker.programs["psql"] = docker.programs["sh"]
        moving.says("clear\n")
        moving.approved = {
            "client": "client-a",
            "list_fingerprint": "0" * 64,
            "proposal_fingerprint": "2e" * 32,
            "app": {"name": APPS_NAME, "uuid": APP},
            "databases": [{"name": DATABASES_NAME, "uuid": DATABASE}],
        }
        moving.keep_the_list()
        _done_by(hand, monkeypatch, journal, "write_move", lambda c, a, r: ("write", r["state"]))
        _done_by(hand, monkeypatch, journal, "write_created", lambda name, r: ("record", name))
        _done_by(hand, monkeypatch, journal, "remove_created", lambda c, name: ("forget", name))
        for act in ("connect", "disconnect"):
            _done_by(hand, monkeypatch, docker, act, lambda i, network, act=act: (act, network))
        docker.executed.clear()
        coolify.sent.clear()
        yield moving


@pytest.fixture
def moving(tmp_path, monkeypatch):
    with moving_landlord(tmp_path, monkeypatch) as made:
        yield made
