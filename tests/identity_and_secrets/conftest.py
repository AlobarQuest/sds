"""A fake secret store, and made-up clients, values, and actors. No value here is a real secret."""

from dataclasses import dataclass, field

import pytest

from sds.identity_and_secrets.store import Read, StoreAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client
from sds.orchestrator.actors import Actor, ActorKind

MADE_UP = "made-up-value-for-tests-1"
ANOTHER_MADE_UP = "made-up-value-for-tests-2"


@dataclass
class FakeStore:
    """A store that answers from a dict, and keeps every name it was asked for.

    `replies` holds, for a name, what the store says: a text, `None` for not there, or any other
    object to stand for a reply that isn't an answer. A name not in `replies` couldn't be checked.
    """

    client: Client
    replies: dict[str, object] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)

    def look_up(self, name: str) -> object:
        self.asked.append(name)
        if name not in self.replies:
            return StoreAnswer(name, Read.COULDNT_CHECK, reason="the fake store wasn't reached")
        reply = self.replies[name]
        if reply is None:
            return StoreAnswer(name, Read.NOT_THERE)
        if isinstance(reply, str):
            return StoreAnswer(name, Read.THE_VALUE, value=SecretValue(reply))
        return reply


@pytest.fixture
def client():
    return Client("Client A", "a login at the client's identity provider")


@pytest.fixture
def other_client():
    return Client("Client B", "a login at the client's identity provider")


@pytest.fixture
def store(client):
    return FakeStore(client, {"database_password": MADE_UP, "unused_token": None})


@pytest.fixture
def held():
    return SecretValue(MADE_UP)


@pytest.fixture
def other_held():
    return SecretValue(ANOTHER_MADE_UP)


@pytest.fixture
def instance_actor():
    return Actor(ActorKind.INSTANCE, "instance-a")


@pytest.fixture
def module_actor():
    return Actor(ActorKind.MODULE, "secret-store-module")
