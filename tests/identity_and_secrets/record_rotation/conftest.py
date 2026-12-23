"""The record's password, rotated on a real PostgreSQL that asks the instance's role for it. The
store is in memory, and the landlord's part is played by the server's own user, who gives the role
the verifier it's asked for. Every value is made when the tests run."""

import os
import secrets
from contextlib import contextmanager
from functools import partial
from typing import Any

import psycopg
import pytest

from sds.identity_and_secrets.inventory import RECORD_PASSWORD, RECORD_PASSWORD_KEPT
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.landlord_role_password import (
    RolePassword,
    RolePasswordAnswer,
    couldnt_change,
)
from sds.identity_and_secrets.record_rotation import RecordRotation
from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client
from sds.record.connects import connected, signs_in
from tests.identity_and_secrets.rotation.conftest import Vault
from tests.record.conftest import Server, passwords_are_asked_of, read_test_address, set_password

SECRET = RECORD_PASSWORD
WORK = "a made-up rotation of the record's password"


class StoppedError(Exception):
    """The instance stopped here: nothing after it was done."""


class Landlord:
    """Changes the role's password. `answers` is what it says in place of changing it, `loses` has
    it change it and its answer lost, and `asked` counts its asks."""

    def __init__(self, server):
        self._server = server
        self.answer, self.loses, self.asked = None, False, 0

    def change(self, verifier):
        self.asked += 1
        if self.answer is not None:
            return self.answer
        set_password(self._server, self._server.running, verifier.reveal())
        return couldnt_change("the reply was lost") if self.loses else CHANGED


class Reach:
    """What one run of the instance reaches of `owner`. The run ends right before, or right after,
    the act `ends_at` names, and from then on it reaches nothing."""

    def __init__(self, world, owner, ended):
        self._world, self._owner, self._ended = world, owner, ended

    def __getattr__(self, name):
        does = getattr(self._owner, name)
        if not callable(does):
            return does

        def reached(*given):
            when, act = self._world.ends_at or (None, None)
            if self._ended or (when, act) == ("before", name):
                self._ended.append(name)
                raise StoppedError
            answer = does(*given)
            if (when, act) == ("after", name):
                self._ended.append(name)
                raise StoppedError
            return answer

        return reached


CHANGED = RolePasswordAnswer(RolePassword.CHANGED)
REFUSED = RolePasswordAnswer(RolePassword.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)


class RecordWorld:
    def __init__(self, server, database):
        self.server, self.database = server, database
        self.client = Client("Client A", "a login at the client's identity provider")
        self.old = SecretValue(secrets.token_hex(16))
        self.vault = Vault(self.client, main={SECRET: self.old})
        self.landlord = Landlord(server)
        self.new_instance()

    def new_instance(self):
        """The instance starts again: what it held in memory is gone, and it reaches everything."""
        self.ends_at, ended = None, []
        # Any: each of its methods is found when it's called.
        vault: Any = Reach(self, self.vault, ended)
        landlord: Any = Reach(self, self.landlord, ended)
        self.rotation = RecordRotation(
            client=self.client,
            store=vault,
            writer=vault,
            temporaries=vault,
            change=landlord.change,
            signs_in=self.signs_in,
            set_aside=self.set_aside,
        )

    def _connect(self, value):
        url = self.server.url.set(database=self.database.name, username=self.server.running)
        address = url.set(password=value.reveal()).render_as_string(hide_password=False)
        return psycopg.connect(address, connect_timeout=10)

    @contextmanager
    def takes_nobody(self):
        """The server takes the role's password, and then has no connection left for it."""
        role = self.server.running
        self.server.run(f"ALTER ROLE {role} CONNECTION LIMIT 0")
        yield
        self.server.run(f"ALTER ROLE {role} CONNECTION LIMIT -1")

    @property
    def signs_in(self):
        return partial(signs_in, self._connect)

    def set_aside(self):
        names = (RECORD_PASSWORD, RECORD_PASSWORD_KEPT)
        return tuple(value for _, name, value in self.vault.temporaries.values() if name in names)

    def instance_connects(self):
        """Whether the instance reaches its record as it would on a start: with the secret's value,
        or one set aside."""
        connected(self._connect, self.vault.main[SECRET], self.set_aside).close()
        return True

    @property
    def new(self):
        """The new value, wherever the store holds it."""
        held = (self.vault.main[SECRET], *(each for _, _, each in self.vault.temporaries.values()))
        return next(each for each in held if each != self.old)

    def made(self):
        answer = self.rotation.make(WORK, SECRET)
        assert answer.temporary is not None and answer.new is not None
        return answer.temporary, answer.new

    def kept(self, temporary, made):
        answer = self.rotation.keep(WORK, SECRET, temporary, made)
        assert answer.kept is not None and answer.old is not None
        return answer.kept, answer.old

    def ready(self):
        """The rotation up to its switch: what the switch is asked with."""
        temporary, made = self.made()
        assert self.rotation.check(WORK, SECRET, temporary).why is None
        kept, old = self.kept(temporary, made)
        return temporary, made, kept, old

    def switch(self, asked):
        return self.rotation.switch(WORK, SECRET, *asked)


@pytest.fixture
def world():
    server = Server(read_test_address(os.environ))
    try:
        server.make_roles()
        passwords_are_asked_of(server, server.running)
        world = RecordWorld(server, server.make_database())
        set_password(server, server.running, world.old.reveal())
        yield world
    finally:
        server.drop_everything()
