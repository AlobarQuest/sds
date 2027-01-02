"""Two clients' apps that Coolify builds, and the command that moves one of them to the landlord's
own build and takes it back: the landlord's own adapter over a fake Coolify that holds several
applications, a fake Docker, and the app's public addresses, which whatever serves them answers.
Nothing here is real."""

import json
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.outbound import Reply
from sds.instance.places import WARDENS_STOP_FILE
from sds.landlord.build_move_checks import new_name
from sds.landlord.coolify import Coolify
from sds.landlord.coolify_copies import PLAIN, PLAIN_SETTINGS
from sds.landlord.coolify_labels import APP_LABEL, DATABASE_LABEL, PREVIEW_LABEL
from sds.landlord.created import APP, DATABASE, created_record
from sds.landlord.docker_moving import HEALTHY
from sds.landlord.move_app import MOVE, PUT_BACK, SHOW, answered
from sds.landlord.move_build import CHECKS, move, put_back, show
from sds.landlord.move_fitness import names_in
from sds.landlord.move_steps import MoveSteps
from sds.landlord.pace import Pace
from sds.landlord.vendors import Container, NewContainer
from tests.fakes.docker.conftest import FakeContainer
from tests.landlord.conftest import (
    COMMIT,
    OTHER_COMMIT,
    FakeCode,
    FakeTokens,
    Placed,
    Running,
    fake_launches,
    json_reply,
    outbound,
    running_landlord,
)
from tests.landlord.creates.conftest import HOSTED_LIST, SUBNETS
from tests.landlord.migrate.conftest import DOCKERFILE, LIMITS, MigratingDocker
from tests.landlord.moves.conftest import World, move_record, place_move, resource

NAME, OLD = "shop-web", "oldappa1"
OTHERS_NAME, OTHERS = "b-shop-web", "oldappb1"
DATABASES_NAME, DATABASES = "shop-data", "dbuuida1"
STORE = "0c" * 32
OURS, SHARED = "client-a-apps", "coolify"
SITES = ("web-a.example.test", "www.web-a.example.test")
LISTED = HOSTED_LIST.replace('apps = ["web-a.example.test"]', f"apps = {json.dumps(SITES)}")
ENTRY = "--add-host web-a.example.test:10.240.250.254"
VALUE_MARK = "zz-made-up-setting-value"
FILES = {"web/Dockerfile": ("100644", DOCKERFILE), "web/app.json": ("100644", b"{}\n")}
VARIABLES = {
    "DATABASE_URL": f"postgres://u:{VALUE_MARK}@{DATABASES}:5432/shop",
    "THEME": f"dark-{VALUE_MARK}",
    "EMPTY": "",
}


class Killed(BaseException):
    """The command's process is killed here."""


@dataclass
class Hand:
    """What the command changed, in order, and after how many changes it's killed. What an ask or
    the landlord's own process does isn't the command's, so it isn't here. `watch` is called at each
    change."""

    did: list[tuple] = field(default_factory=list)
    killed_after: int | None = None
    is_the_commands: bool = False
    watch: Any = lambda: None

    def does(self, *act):
        self.watch()
        if not self.is_the_commands:
            return
        self.did.append(act)
        if self.killed_after is not None:
            self.killed_after -= 1
            if self.killed_after == 0:
                self.killed_after = None
                raise Killed


def application(uuid, name, site, **changed):
    """An application that Coolify builds, as its API gives one, with `changed` in place of its
    values; one of `settings` is in `settings`."""
    settings = {key: allowed[0] for key, allowed in PLAIN_SETTINGS.items()}
    settings |= {"is_auto_deploy_enabled": False} | changed.pop("settings", {})
    plain = {key: allowed[0] for key, allowed in PLAIN.items()}
    return (
        plain
        | {
            "uuid": uuid,
            "name": name,
            "fqdn": ",".join(f"https://{each}" for each in site) or None,
            "git_repository": "made-up-owner/a-web",
            "git_branch": "main",
            "git_commit_sha": COMMIT,
            "base_directory": "/web",
            "dockerfile_location": "/Dockerfile",
            "docker_registry_image_name": None,
            "docker_registry_image_tag": None,
            "ports_exposes": "3000",
            "custom_docker_run_options": ENTRY,
            "limits_cpus": "0.5",
            "limits_cpuset": None,
            "limits_cpu_shares": 1024,
            "limits_memory": "256m",
            "limits_memory_swap": "0",
            "limits_memory_swappiness": 60,
            "limits_memory_reservation": "0",
            "max_restart_count": 10,
            "health_check_enabled": True,
            "health_check_type": "http",
            "health_check_command": None,
            "health_check_path": "/health",
            "health_check_port": None,
            "health_check_host": "localhost",
            "health_check_method": "GET",
            "health_check_return_code": 200,
            "health_check_scheme": "http",
            "health_check_response_text": None,
            "health_check_interval": 7,
            "health_check_timeout": 5,
            "health_check_retries": 10,
            "health_check_start_period": 5,
        }
        | changed
        | {"settings": settings}
    )


def variable(key, value, **changed):
    given = {"key": key, "value": value or None, "real_value": value or None, "is_preview": False}
    flags = {"is_literal": False, "is_multiline": False, "is_shown_once": False}
    return given | flags | {"is_runtime": True, "is_buildtime": False, "comment": None} | changed


class FakeCoolify:
    """Coolify 4.7.13, by its source, as far as the command asks it. A new container starts while
    the old one runs, with the labels for the domains that the application holds then. Once it's
    healthy the old one goes, and one that isn't goes itself. A stop takes the containers away some
    time after its answer."""

    def __init__(self, docker, hand: Hand):
        self.docker, self.hand = docker, hand
        self.apps: dict[str, dict] = {}
        self.variables: dict[str, list[dict]] = {}
        self.networks: dict[str, str] = {}
        self.storages: dict[str, dict] = {}
        self.tasks: dict[str, list] = {}
        self.statuses: dict[str, list[str]] = {}
        # Each start of an application: its uuid, and the commit or the image it was started at.
        self.started: list[tuple[str, str]] = []
        self.stopping: set[str] = set()
        # Those whose new containers never turn healthy, and those whose stop never ends.
        self.unhealthy: set[str] = set()
        self.stuck = False
        # What fails: a method and the last part of a path; and whether the reply alone is lost.
        self.failing: set[tuple[str, str]] = set()
        self.losing_the_create = False
        # What a read of an application gives in place of it: a reply, or an error with none.
        self.reads_as: dict[str, Reply | Exception] = {}
        self.hides: set[str] = set()
        self.containers = self.made = 0
        self.ignores_domains = False

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        split = urlsplit(url)
        parts = split.path.removeprefix("/api/v1/").split("/")
        given = json.loads(body) if body else {}
        if (method, parts[-1]) in self.failing:
            return json_reply(500, {"message": VALUE_MARK})
        if split.path == "/api/v1/version":
            return Reply(200, b"4.7.13")
        if parts[0] == "projects":
            return self._environment(parts[1])
        if parts[0] == "databases":
            return json_reply(200, {"internal_db_url": f"postgres://u:p@{parts[1]}:5432/shop"})
        if parts[0] == "deployments":
            listed = [{"status": e} for e in reversed(self.statuses.get(parts[2], []))]
            return json_reply(200, {"count": len(listed), "deployments": listed})
        if (method, parts) == ("POST", ["deploy"]):
            return self._deploys(parse_qs(split.query)["uuid"][0])
        if (method, parts) == ("POST", ["applications", "dockerimage"]):
            return self._creates(given)
        uuid, *rest = parts[1:]
        instead = self.reads_as.get(uuid) if (method, rest) == ("GET", []) else None
        if isinstance(instead, Exception):
            raise instead
        if instead is not None:
            return instead
        if uuid not in self.apps:
            return json_reply(404, {"message": "Application not found.", "more": VALUE_MARK})
        if method == "GET":
            return self._reads(uuid, rest)
        if (method, rest) == ("PATCH", ["envs", "bulk"]):
            return self._sets(uuid, given["data"])
        if (method, rest) == ("PATCH", []):
            return self._changes(uuid, given)
        if (method, rest) == ("POST", ["restart"]):
            self._queues(uuid)
            return json_reply(200, {"message": "made up", "deployment_uuid": "made-up"})
        assert (method, rest) == ("POST", ["stop"]), f"{method} {split.path} is never sent"
        assert parse_qs(split.query) == {"docker_cleanup": ["false"]}
        self.stopping.add(uuid)
        self.hand.does("stop", uuid)
        return json_reply(200, {"message": "Application stopping request queued."})

    def _environment(self, project):
        listed = [
            {"uuid": uuid, "name": each["name"]}
            for uuid, each in self.apps.items()
            if each.get("project", "projecta") == project
        ]
        return json_reply(200, {"applications": listed, "postgresqls": []})

    def _reads(self, uuid, rest):
        if not rest:
            return json_reply(200, self.apps[uuid])
        if rest == ["envs"]:
            hidden = self.hides if uuid == OLD else set()
            listed = [
                {k: v for k, v in each.items() if k not in ("value", "real_value")}
                if each["key"] in hidden
                else each
                for each in self.variables.get(uuid, [])
            ]
            return json_reply(200, listed)
        if rest == ["storages"]:
            none = {"persistent_storages": [], "file_storages": []}
            return json_reply(200, self.storages.get(uuid, none))
        if rest == ["destinations"]:
            return json_reply(200, [{"network": self.networks[uuid], "server_uuid": "serverone"}])
        assert rest == ["scheduled-tasks"], rest
        return json_reply(200, self.tasks.get(uuid, []))

    def _creates(self, given):
        assert given["is_auto_deploy_enabled"] is False
        assert given["autogenerate_domain"] is False
        assert "domains" not in given
        self.made += 1
        uuid = f"newapp{self.made}"
        kept = ("docker_registry_image_name", "docker_registry_image_tag", "ports_exposes")
        self.apps[uuid] = application(
            uuid,
            given["name"],
            (),
            build_pack="dockerimage",
            custom_docker_run_options="",
            health_check_path="/",
            limits_cpus=given["limits_cpus"],
            limits_memory=given["limits_memory"],
            **{key: given[key] for key in kept},
        ) | {"project": given["project_uuid"]}
        assert given["destination_uuid"] == "destinationa1"
        self.networks[uuid], self.variables[uuid] = OURS, []
        self.hand.does("create", uuid)
        if self.losing_the_create:
            return json_reply(500, {"message": VALUE_MARK})
        return json_reply(201, {"uuid": uuid})

    def _sets(self, uuid, given):
        held = {each["key"]: each for each in self.variables[uuid]}
        for each in given:
            new = {**variable(each["key"], ""), **held.get(each["key"], {}), **each}
            held[each["key"]] = new | {"value": each["value"] or None}
            held[each["key"]]["real_value"] = each["value"] or None
        self.variables[uuid] = list(held.values())
        self.hand.does("variables", uuid)
        return json_reply(201, [{"key": each["key"]} for each in given])

    def _changes(self, uuid, given):
        forced = given.pop("force_domain_override", False)
        if "domains" not in given:
            self.apps[uuid] |= given
            self.hand.does("change", uuid, *sorted(given))
            return json_reply(200, {"uuid": uuid})
        wanted = {each for each in given["domains"].split(",") if each}
        conflicts = [
            {"domain": domain, "resource_uuid": other, "message": VALUE_MARK}
            for other, each in self.apps.items()
            for domain in sorted(wanted & set((each["fqdn"] or "").split(",")))
            if other != uuid
        ]
        if conflicts and not forced:
            return json_reply(409, {"message": "made up", "conflicts": conflicts})
        if not self.ignores_domains:
            self.apps[uuid]["fqdn"] = given["domains"] or None
        self.hand.does("domains", uuid, len(wanted))
        return json_reply(200, {"uuid": uuid})

    def _deploys(self, uuid):
        self._queues(uuid)
        self.hand.does("start", uuid)
        started = [{"resource_uuid": uuid, "deployment_uuid": "made-up"}]
        return json_reply(200, {"deployments": started})

    def _queues(self, uuid):
        self.statuses.setdefault(uuid, []).append("queued")
        self.started.append((uuid, self.apps[uuid]["git_commit_sha"]))

    def goes_on(self):
        """The next thing that each deployment and each stop under way does."""
        if self.stuck:
            return
        for uuid in sorted(self.stopping):
            self._take_away(uuid, lambda container: True)
        self.stopping.clear()
        for uuid, statuses in self.statuses.items():
            if statuses and statuses[-1] == "queued":
                statuses[-1] = "in_progress"
                self.runs(uuid, health="starting")
            elif statuses and statuses[-1] == "in_progress":
                is_healthy = uuid not in self.unhealthy
                statuses[-1] = "finished" if is_healthy else "failed"
                new = f"{self.newest(uuid)}"
                self._take_away(uuid, lambda each, new=new: (each != new) is is_healthy)
                self.docker.standing.pop(new, None)
                self.docker.health_of[new] = lambda: HEALTHY

    def deleted(self, *uuids):
        """Each is deleted in Coolify, with its containers and its deployments."""
        for uuid in uuids:
            del self.apps[uuid]
            self.statuses.pop(uuid, None)
            self._take_away(uuid, lambda container: True)

    def newest(self, uuid):
        return [i for i, e in self.docker.hosted.items() if e.labels.get(APP_LABEL) == uuid][-1]

    def _take_away(self, uuid, is_gone):
        for i, each in list(self.docker.hosted.items()):
            if each.labels.get(APP_LABEL) == uuid and is_gone(i):
                del self.docker.hosted[i]

    def runs(self, uuid, health=HEALTHY):
        """Puts up a container of the application as it's set now."""
        app = self.apps[uuid]
        if app["build_pack"] == "dockerimage":
            image = f"{app['docker_registry_image_name']}:{app['docker_registry_image_tag']}"
            image_id = self.docker.image_id(image)
            assert image_id is not None, "Coolify has no such image to run"
        else:
            image = f"{uuid}:{app['git_commit_sha']}"
            image_id = f"sha256:{image}"
        self.containers += 1
        container = f"{self.containers:064x}"
        labels = {APP_LABEL: uuid, PREVIEW_LABEL: "0"}
        for at, domain in enumerate((app["fqdn"] or "").split(",")):
            if domain:
                router = f"traefik.http.routers.https-{at}-{uuid}.rule"
                labels[router] = f"Host(`{urlsplit(domain).hostname}`) && PathPrefix(`/`)"
                port = f"traefik.http.services.https-{at}-{uuid}.loadbalancer.server.port"
                labels[port] = app["ports_exposes"].split(",")[0]
        name = f"{uuid}-20261215T{self.containers:06}"
        networks = (self.networks[uuid],)
        self.docker.hosted[container] = Container(
            name, labels, networks, True, image, container, image_id
        )
        self.docker.health_of[container] = lambda: health
        if health != HEALTHY:
            self.docker.standing[container] = {"health": health}


@dataclass
class Moving:
    """The landlord's server, with the command to run on it."""

    running: Running
    folder: Path
    hand: Hand
    coolify: FakeCoolify
    docker: Any
    code: FakeCode
    world: World
    # The applications that run and answer no one as they should.
    broken: set[str] = field(default_factory=set)
    # Each moment at which neither of the app's applications served it.
    gaps: list[list[tuple]] = field(default_factory=list)
    asked: list[str] = field(default_factory=list)
    # Done once at the next wait.
    then: list = field(default_factory=list)

    @property
    def state(self):
        return self.folder / "state"

    @property
    def steps(self):
        sender = outbound(self._site)
        return MoveSteps(self.running.served, self.docker, sender, self.state, self.pace)

    @property
    def pace(self):
        clock = self.running.launches.now
        return Pace(lambda: clock().timestamp(), self.waits)

    def waits(self, seconds):
        self.running.launches.now.move(seconds)
        commands, self.hand.is_the_commands = self.hand.is_the_commands, False
        try:
            if self.then:
                self.then.pop(0)()
            self.coolify.goes_on()
            self.world.hold()
            self.watch()
        finally:
            self.hand.is_the_commands = commands

    def serving(self, host=SITES[0]):
        """The application of each container that the proxy has for `host`, by what runs."""
        return [
            each.labels[APP_LABEL]
            for i, each in self.docker.hosted.items()
            if each.running
            and host in names_in(each.labels)
            and self.docker.standing.get(i, {}).get("health", HEALTHY) == HEALTHY
        ]

    def watch(self):
        if any(not self.serving(each) for each in SITES):
            self.gaps.append(list(self.hand.did))

    def _site(self, method, url, headers, body, timeout, largest_body=None):
        host = str(urlsplit(url).hostname)
        self.asked.append(host)
        serving = sorted(self.serving(host))
        if not serving:
            return Reply(503, b"")
        return Reply(500 if set(serving) & self.broken else 200, b"")

    def _run(self, what, act):
        self.hand.is_the_commands = True
        try:
            return answered(self.steps, CHECKS[what], act, only_reads=what == SHOW)
        finally:
            self.hand.is_the_commands = False

    def move(self, client="client-a", app=NAME):
        return self._run(MOVE, lambda steps: move(steps, client, app))

    def put_back(self, client="client-a", app=NAME, not_answering=False):
        return self._run(PUT_BACK, lambda steps: put_back(steps, client, app, not_answering))

    def show(self, client="client-a", app=NAME):
        return self._run(SHOW, lambda steps: show(steps, client, app))

    def moved(self):
        """The same, once the app has moved."""
        result = self.move()
        assert result.answer is Answer.PASSED, result.reason
        self.hand.did.clear()
        return self

    def deploys(self):
        """The status of a deploy that the instance asks for."""
        asked = {"resource": NAME, "commit": OTHER_COMMIT}
        return self.running.ask(DEPLOY_PATH, asked)[0]

    def refused(self, answer=Answer.FAILED, **named):
        """The reason of a move that was refused, with nothing changed anywhere."""
        # The first read of a new list keeps a copy of it.
        self.running.served.clients.read()
        before = self.everything()
        result = self.move(**named)
        assert result.answer is answer, result
        if answer is Answer.FAILED:
            assert result.reason.startswith("refused, and nothing is changed"), result.reason
        assert self.everything() == before
        assert self.hand.did == []
        assert self.docker.builds == []
        return result.reason

    def everything(self):
        return self.kept(), dict(self.docker.hosted), self._at_coolify()

    def others(self):
        """All there is of the other client's: its records, its application, and what runs."""
        kept = {k: v for k, v in self.kept().items() if Path(k).name.startswith("client-b")}
        hosted = [e for e in self.docker.hosted.values() if OTHERS in e.labels.values()]
        return kept, hosted, json.dumps([self.coolify.apps[OTHERS], self.coolify.variables[OTHERS]])

    def _at_coolify(self):
        return json.dumps([self.coolify.apps, self.coolify.variables, self.coolify.statuses])

    def kept(self):
        """Each file of the landlord's state but its locks."""
        return {
            str(path.relative_to(self.state)): path.read_bytes()
            for path in sorted(self.state.rglob("*"))
            if path.is_file() and path.suffix != ".lock"
        }

    def says(self, text):
        """Puts the Warden's stop of the client at `text`, or takes it away."""
        path = self.docker.containers_["client-a-instance"].root / str(WARDENS_STOP_FILE)[1:]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        if text is not None:
            path.write_text(text)

    def record(self):
        return json.loads((self.state / "build-moves" / f"client-a.{NAME}.json").read_text())

    def created(self, client="client-a", name=NAME):
        return json.loads((self.state / "created" / f"{client}.{name}.json").read_text())

    def old_runs_as(self, **changed):
        """Changes how Docker gives the old application's container."""
        container = self.coolify.newest(OLD)
        self.docker.hosted[container] = replace(self.docker.hosted[container], **changed)

    def refused_by_the_stop(self):
        self.running.served.clients.read()
        before = self.everything()
        result = self.move()
        assert result.answer is Answer.FAILED
        assert "the Warden's stop" in result.reason
        assert (self.everything(), self.hand.did) == (before, [])

    def runs_another_image(self, container):
        found = self.docker.hosted[container]
        self.docker.hosted[container] = replace(found, image_id="sha256:another")

    def old_store_runs_on(self, *networks):
        """Has the database's container start again on `networks`, as the hosting starts it."""
        self.docker.hosted[STORE] = replace(self.docker.hosted[STORE], networks=networks)

    @property
    def new(self):
        """The one application of the new one's name, or None; it's never two."""
        found = [u for u, each in self.coolify.apps.items() if each["name"] == new_name(NAME)]
        assert len(found) <= 1
        return found[0] if found else None

    def values(self, uuid):
        return {each["key"]: each["value"] or "" for each in self.coolify.variables[uuid]}

    @property
    def built(self):
        """The commit of each build asked of Docker, in order."""
        return [each["image"].rpartition(":")[2] for each in self.docker.builds]

    def runs_of(self, uuid):
        """The commit that each running container of the application runs."""
        hosted = self.docker.hosted.values()
        return [e.image[-40:] for e in hosted if e.labels.get(APP_LABEL) == uuid and e.running]

    def was_taken_over(self):
        """Has the app be one that a takeover moved: its containers come up on the shared network,
        and the landlord holds it and its database on the client's."""
        self.coolify.networks[OLD] = SHARED
        resources = [
            resource("app", OLD, name=NAME),
            resource("database", DATABASES, name=DATABASES_NAME),
        ]
        place_move(
            self.state, move_record("moved", app=OLD, resources=resources, before={"pin": "HEAD"})
        )


def _noted(hand, monkeypatch, target, name, act):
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
    docker, hand, code = MigratingDocker(folder / "docker"), Hand(), FakeCode(files=dict(FILES))
    docker.networks_ |= {name: (subnet, {}) for name, subnet in SUBNETS.items()}
    docker.networks_[SHARED] = ("10.0.1.0/24", {})
    coolify = FakeCoolify(docker, hand)
    hosting: Any = Coolify("coolify.example.test", Placed("made-up-token"), outbound(coolify))
    launches = fake_launches(folder, docker=docker, code=code)
    made: list[Moving] = []
    pace = Pace(lambda: launches.now().timestamp(), lambda seconds: made[0].waits(seconds))
    with running_landlord(
        folder, FakeTokens(), hosting, launches=launches, migrations=LIMITS, pace=pace
    ) as running:
        (folder / "clients.toml").write_text(LISTED)
        journal = launches.journal
        instance = NewContainer("made-up", (), {}, "client-a-instance", 1, 1, "/")
        docker.containers_["client-a-instance"] = FakeContainer(
            instance, folder / "instance", ["client-a-instance"], started=True
        )
        docker.hosted[STORE] = Container(
            DATABASES, {DATABASE_LABEL: DATABASES}, (OURS,), True, "made-up-postgres", STORE
        )
        coolify.apps[OLD] = application(OLD, "made-up-name", SITES)
        coolify.apps[OTHERS] = application(OTHERS, "other-name", ("web-b.example.test",)) | {
            "project": "projectb",
            "git_repository": "made-up-owner/b-web",
        }
        coolify.networks |= {OLD: OURS, OTHERS: "client-b-apps"}
        coolify.variables[OLD] = [variable(key, value) for key, value in VARIABLES.items()]
        coolify.variables[OTHERS] = [variable("THEME", f"other-{VALUE_MARK}")]
        coolify.runs(OLD)
        coolify.runs(OTHERS)
        for client, name, kind, uuid in (
            ("client-a", NAME, APP, OLD),
            ("client-a", DATABASES_NAME, DATABASE, DATABASES),
            ("client-b", OTHERS_NAME, APP, OTHERS),
        ):
            journal.write_created(name, created_record(client, kind, uuid, 500, 256))
        world = World(running, folder / "state")
        moving = Moving(running, folder, hand, coolify, docker, code, world)
        made.append(moving)
        hand.watch = moving.watch
        moving.says("clear\n")
        for name, act in (
            ("write_build_move", lambda c, a, record: ("write", record["state"])),
            ("write_created", lambda name, record: ("record", record["uuid"])),
            ("write_app_source", lambda c, a, record: ("source",)),
            ("remove_app_source", lambda c, a: ("no source",)),
        ):
            _noted(hand, monkeypatch, journal, name, act)
        docker.executed.clear()
        yield moving


@pytest.fixture
def moving(tmp_path, monkeypatch):
    with moving_landlord(tmp_path, monkeypatch) as made:
        yield made
