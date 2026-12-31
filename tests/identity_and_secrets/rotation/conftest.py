"""A made-up world for a rotation: the client's store at Bitwarden, Change Manager's placed file,
the instance's acceptance of Change Manager's credential, and Change Manager's health.

No value here is a real credential.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from itertools import count

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from sds.identity_and_secrets.landlord_place import Place, PlaceAnswer
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.rotation import CHANGE_MANAGER_CREDENTIAL, Rotation
from sds.identity_and_secrets.rotation_call import StepAnswer
from sds.identity_and_secrets.rotations import Rotations
from sds.identity_and_secrets.store import (
    Create,
    CreateAnswer,
    Delete,
    DeleteAnswer,
    Read,
    StoreAnswer,
    TemporaryRead,
    TemporaryReadAnswer,
    Write,
    WriteAnswer,
)
from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client
from sds.modules.health.answers import HealthAnswer

OLD = SecretValue("made-up-old-credential")
NEW = SecretValue("made-up-new-credential")
WORK = "a made-up rotation"
CONTAINER = "change-manager-a"
SECRET = CHANGE_MANAGER_CREDENTIAL


@dataclass
class Vault:
    """SDS's own project for the client: each main secret by name, and each temporary by ID.
    `refuse` and `fail` name the operations it refuses, or couldn't check; `lose` names the writes
    that land but answer couldn't check, as a reply lost on the way back does."""

    client: Client
    main: dict[str, SecretValue] = field(default_factory=dict)
    temporaries: dict[str, tuple[str, str, SecretValue]] = field(default_factory=dict)
    refuse: set[str] = field(default_factory=set)
    fail: set[str] = field(default_factory=set)
    lose: set[str] = field(default_factory=set)
    asked: list[str] = field(default_factory=list)
    numbers: Iterator[int] = field(default_factory=lambda: count(1))

    def look_up(self, name: str) -> object:
        self.asked.append("read")
        if "read" in self.fail:
            return StoreAnswer(name, Read.COULDNT_CHECK, reason="the made-up store failed")
        if name not in self.main:
            return StoreAnswer(name, Read.NOT_THERE)
        return StoreAnswer(name, Read.THE_VALUE, value=self.main[name])

    def write_value(self, name: str, value: SecretValue) -> object:
        self.asked.append("write")
        if "write" in self.refuse:
            return WriteAnswer(name, Write.REFUSED, reason="the made-up store refused")
        if "write" in self.fail:
            return WriteAnswer(name, Write.COULDNT_CHECK, reason="the made-up store failed")
        self.main[name] = value
        return self._written(name, "write")

    def create_temporary(self, work: str, name: str, value: SecretValue) -> object:
        self.asked.append("create")
        if "create" in self.refuse:
            return CreateAnswer(name, Create.REFUSED, reason="the made-up store refused")
        if "create" in self.fail:
            return CreateAnswer(name, Create.COULDNT_CHECK, reason="the made-up store failed")
        found = [key for key, (w, n, _) in self.temporaries.items() if (w, n) == (work, name)]
        secret_id = found[0] if found else f"temporary-{next(self.numbers)}"
        self.temporaries[secret_id] = (work, name, value)
        return CreateAnswer(name, Create.CREATED, secret_id=secret_id)

    def read_temporary(self, work: str, name: str, secret_id: str) -> object:
        self.asked.append("read temporary")
        if "read temporary" in self.fail:
            return TemporaryReadAnswer(
                name, TemporaryRead.COULDNT_CHECK, reason="the made-up store failed"
            )
        held = self.temporaries.get(secret_id)
        if held is None or held[:2] != (work, name):
            return TemporaryReadAnswer(name, TemporaryRead.REFUSED, reason="not that temporary")
        return TemporaryReadAnswer(name, TemporaryRead.THE_VALUE, value=held[2])

    def write_temporary(self, work: str, name: str, secret_id: str, value: SecretValue) -> object:
        self.asked.append("write temporary")
        if "write temporary" in self.fail:
            return WriteAnswer(name, Write.COULDNT_CHECK, reason="the made-up store failed")
        self.temporaries[secret_id] = (work, name, value)
        return self._written(name, "write temporary")

    def _written(self, name: str, operation: str) -> WriteAnswer:
        if operation in self.lose:
            return WriteAnswer(name, Write.COULDNT_CHECK, reason="the made-up reply was lost")
        return WriteAnswer(name, Write.WRITTEN)

    def delete_temporary(self, work: str, name: str, secret_id: str) -> object:
        self.asked.append("delete")
        if "delete" in self.refuse:
            return DeleteAnswer(name, Delete.REFUSED, reason="the made-up store refused")
        if self.temporaries.pop(secret_id, None) is None:
            return DeleteAnswer(name, Delete.NOT_THERE)
        return DeleteAnswer(name, Delete.DELETED)


@dataclass
class ChangeManager:
    """Change Manager's placed credential, as the landlord places it. `refuse` and `fail` name the
    values whose place is refused, or couldn't check; `healthy` is what its health read gives.
    With `takes` false, a place answers placed and Change Manager keeps the value it held."""

    placed: SecretValue
    takes: bool = True
    refuse: set[str] = field(default_factory=set)
    fail: set[str] = field(default_factory=set)
    healthy: Answer = Answer.PASSED
    places: list[SecretValue] = field(default_factory=list)

    def place(self, container: str, name: str, value: SecretValue) -> PlaceAnswer:
        self.places.append(value)
        if value.reveal() in self.refuse:
            return PlaceAnswer(Place.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
        if value.reveal() in self.fail:
            return PlaceAnswer(Place.COULDNT_CHECK, reason="the made-up landlord failed")
        if self.takes:
            self.placed = value
        return PlaceAnswer(Place.PLACED, container=container, name=name)

    def health(self) -> HealthAnswer:
        if self.healthy is Answer.PASSED:
            return HealthAnswer(Answer.PASSED)
        return HealthAnswer(self.healthy, reason="the made-up health read said so")


@dataclass
class Instance:
    """The instance's acceptance of Change Manager's credential, and a probe of its paths. `broken`
    makes the probe answer that, whatever the value."""

    accepted: ChangeManagerCredential
    broken: Answer | None = None

    def opens(self, value: SecretValue) -> Answer:
        if self.broken is not None:
            return self.broken
        return Answer.PASSED if self.accepted.opens(value) else Answer.FAILED


@dataclass
class World:
    vault: Vault
    change_manager: ChangeManager
    instance: Instance
    rotation: Rotation

    @property
    def rotations(self) -> Rotations:
        """What the station asks. No test of this world asks for the record's password's."""
        return Rotations({SECRET: self.rotation, RECORD_PASSWORD: self.rotation})


@pytest.fixture
def client():
    return Client("Client A", "a login at the client's identity provider")


@pytest.fixture
def world(client):
    return world_of(client)


def world_of(client: Client, new_value: Callable[[], SecretValue] = lambda: NEW) -> World:
    vault = Vault(client, main={SECRET: OLD})
    change_manager = ChangeManager(placed=OLD)
    instance = Instance(ChangeManagerCredential([OLD.fingerprint]))
    rotation = Rotation(
        client=client,
        store=vault,
        writer=vault,
        temporaries=vault,
        place=change_manager.place,
        container=CONTAINER,
        accepted=instance.accepted,
        opens=instance.opens,
        taken=lambda: instance.opens(change_manager.placed),
        health=change_manager.health,
        new_value=new_value,
    )
    return World(vault, change_manager, instance, rotation)


def made(world: World) -> str:
    """Make's step: the new value in a temporary secret. Gives its ID."""
    answer = world.rotation.make(WORK, SECRET)
    assert answer.temporary is not None
    assert answer.new == NEW.fingerprint
    return answer.temporary


def switched(world: World, temporary: str) -> StepAnswer:
    """Release's two steps, for the new value Make made: the old value kept aside, then the switch.
    A keep that isn't done leaves the switch a copy that isn't there."""
    kept = world.rotation.keep(WORK, SECRET, temporary, NEW.fingerprint)
    copy, old = kept.kept or "no copy", kept.old or OLD.fingerprint
    return world.rotation.switch(WORK, SECRET, temporary, NEW.fingerprint, copy, old)
