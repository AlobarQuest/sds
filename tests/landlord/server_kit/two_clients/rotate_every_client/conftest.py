"""The Warden's one command over two made-up clients on one server, once the kit has run and a
person has cleared each stop. Each client's instance runs the real `sds-rotate-secret`, on the
settings the kit placed, over a record of its own; and between two looks it goes on with its
rotations, by the real stages, over a store, a Change Manager, and a record's role of its own. No
value here is real."""

import base64
import io
import json
from contextlib import nullcontext, redirect_stdout
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import structlog
from kit_record import SETTINGS_FILE
from rotate_every_client import COMMAND, LIMIT, main

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from sds.identity_and_secrets.landlord_role_password import RolePassword, RolePasswordAnswer
from sds.identity_and_secrets.record_rotation import RecordRotation
from sds.identity_and_secrets.rotations import Rotations
from sds.identity_and_secrets.scram import verifier_for
from sds.identity_and_secrets.values import SecretValue
from sds.instance.instance_secrets import client_of
from sds.instance.places import WARDENS_STOP_FILE
from sds.instance.rotate_secret import main as rotate_secret
from sds.instance.wardens_stop import StopFile
from sds.landlord.vendors import Executed
from sds.members_and_directives.people import Client
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.place import where_it_stands
from tests.identity_and_secrets.rotation.conftest import OLD, SECRET, world_of
from tests.landlord.server_kit.two_clients.conftest import FIRST, SECOND, TwoClients
from tests.members_and_directives.rotation.conftest import RotationFlow

WARDEN = "a made-up Warden"
# The look at which a rotation that nothing holds up is shown to have ended.
LAST_LOOK = 5
BEGAN = datetime(2026, 12, 31, 9, tzinfo=UTC)
CHANGED = RolePasswordAnswer(RolePassword.CHANGED)


class Role:
    """The instance's role in its record: it signs in with the password its verifier was made of."""

    def __init__(self, password):
        self.verifier = verifier_for(password).reveal()

    def change(self, verifier):
        self.verifier = verifier.reveal()
        return CHANGED

    def signs_in(self, password):
        opens = _made_of(self.verifier, password)
        return Answer.PASSED if opens else Answer.FAILED


def _made_of(verifier, password):
    salt = base64.b64decode(verifier.split("$")[1].partition(":")[2])
    return verifier_for(password, salt).reveal() == verifier


class BothSecrets:
    """One client's world with each secret SDS rotates, as `RotationFlow` takes a world."""

    def __init__(self, client):
        numbers = count(1)
        world = world_of(client, lambda: SecretValue(f"made-up-{client.name}-{next(numbers)}"))
        self.vault, self.change_manager = world.vault, world.change_manager
        self.old_password = SecretValue(f"made-up-old-password-of-{client.name}")
        self.vault.main[RECORD_PASSWORD] = self.old_password
        self.role = Role(self.old_password)
        passwords = RecordRotation(
            client=client,
            store=self.vault,
            writer=self.vault,
            temporaries=self.vault,
            change=self.role.change,
            signs_in=self.role.signs_in,
            set_aside=lambda: tuple(value for _, _, value in self.vault.temporaries.values()),
        )
        self.rotations = Rotations({SECRET: world.rotation, RECORD_PASSWORD: passwords})


class Clock:
    """The server's time, which only a sleep moves on."""

    def __init__(self):
        self.seconds = 0.0

    def now(self):
        return self.seconds

    def sleep(self, seconds):
        self.seconds += seconds

    def at(self):
        return BEGAN + timedelta(seconds=self.seconds)


@dataclass
class Instance:
    """One client's instance. `answers` are what its command gives in place of running, one for each
    look, in order: an exit code and what it printed, an error it raises, or None to run. While
    `idle`, it goes on with no rotation. `given` is the seconds each command was given. `records` is
    each client's record, and the command uses that of the client its container's settings name."""

    name: str
    folder: Path
    clock: Clock
    records: dict
    answers: list = field(default_factory=list)
    idle: bool = False
    asked: list = field(default_factory=list)
    given: list = field(default_factory=list)

    def __post_init__(self):
        self.flow = RotationFlow(BothSecrets(Client(self.name, "a made-up login")))
        self.records[self.name] = self.record

    @property
    def record(self):
        return self.flow.record

    def run(self, box, given):
        """What the command gives, and then a while of the instance's own work."""
        self.asked.append(given)
        answer = self.answers.pop(0) if self.answers else None
        if isinstance(answer, Exception):
            raise answer
        code, said = answer or self._ran(box, given)
        if not self.idle:
            self.goes_on()
        return Executed(code, said.encode(), False)

    def _ran(self, box, given):
        settings, stop = self.folder / f"{self.name}-settings", self.folder / f"{self.name}-stop"
        settings.write_bytes(box.files[SETTINGS_FILE][0])
        stop.unlink(missing_ok=True)
        if held := box.files.get(str(WARDENS_STOP_FILE)):
            stop.write_bytes(held[0])

        def parts_of(held) -> Any:
            record = self.records[client_of(held).name]
            return SimpleNamespace(record=record, stop=StopFile(stop), rotation_turn=nullcontext)

        argv = [str(settings) if each == SETTINGS_FILE else each for each in given]
        said = io.StringIO()
        with redirect_stdout(said):
            code = rotate_secret(argv, parts_of=parts_of, now=self.clock.at)
        structlog.reset_defaults()
        return code, said.getvalue()

    def goes_on(self, steps=8):
        self.flow.now = self.clock.at()
        for work in self.record.works():
            self.flow.work = work
            for _ in range(steps):
                place = where_it_stands(work, self.record.entries(work))
                if place is not None and place.at_its_end:
                    break
                if self.flow.step().kind is StepKind.STUCK:
                    break

    def everything(self):
        """All that's this client's: its store, its record, its Change Manager, and its role."""
        world = self.flow.world
        return (
            dict(world.vault.main),
            dict(world.vault.temporaries),
            tuple(self.record.kept),
            world.change_manager.placed,
            world.role.verifier,
        )

    @property
    def rotated(self):
        """Whether each secret has a new value, which what uses it takes, and the old one's gone."""
        world = self.flow.world
        credential, password = world.vault.main[SECRET], world.vault.main[RECORD_PASSWORD]
        return {
            SECRET: credential != OLD and world.change_manager.placed == credential,
            RECORD_PASSWORD: password != world.old_password
            and world.role.signs_in(password) is Answer.PASSED,
        }


@dataclass
class TheCommand:
    clients: TwoClients
    instances: dict[str, Instance]
    clock: Clock
    capsys: pytest.CaptureFixture
    said: str = ""

    def __getitem__(self, client):
        return self.instances[client]

    def person_says(self, client, word):
        [world] = [each for each in self.clients if each.kit.settings.name == client]
        assert world.person_says(word) == 0

    def run(self, *given, user=0, limit=LIMIT):
        """The command's exit code, each client's line by its name, and the run's line."""
        self.capsys.readouterr()
        root = self.clients.first.kit.root
        code = main(
            ["--by", WARDEN, *given],
            server=self.clients.server,
            user=lambda: user,
            lock=root / "rotate-every-client.lock",
            root=root,
            limit=limit,
            now=self.clock.now,
            sleep=self.clock.sleep,
            clock=self.clock.at,
        )
        self.said = self.capsys.readouterr().out
        *lines, last = [json.loads(line) for line in self.said.splitlines()]
        assert last["answer"] and "client" not in last
        return code, {line["client"]: line for line in lines}, last


@pytest.fixture
def every(clients, tmp_path, capsys, monkeypatch):
    """Both clients, ready for the command. The second comes first, by its name."""
    clock, records = Clock(), {}
    instances = {name: Instance(name, tmp_path, clock, records) for name in (SECOND, FIRST)}
    containers = {f"{name}-instance": instance for name, instance in instances.items()}
    server, execute = clients.server, clients.server.execute

    def executes(name, command, folder, seconds, cap):
        if command[0] == COMMAND:
            containers[name].given.append(seconds)
            return containers[name].run(server.boxes[name], list(command[1:]))
        return execute(name, command, folder, seconds, cap)

    monkeypatch.setattr(server, "execute", executes)
    for world in clients:
        assert world.person_says("clear") == 0
    return TheCommand(clients, instances, clock, capsys)
