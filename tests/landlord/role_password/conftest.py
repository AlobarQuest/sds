"""A landlord with client-a's record listed, and what its database is asked to run."""

import pytest

from sds.identity_and_secrets.landlord_role_password import ROLE_PASSWORD_PATH
from sds.identity_and_secrets.scram import verifier_for
from sds.identity_and_secrets.values import SecretValue
from tests.landlord.conftest import LIST, record_table

CONTAINER, RECORD = "recorduuida1", "client-a-record"
# Made up when the tests run.
PASSWORD = SecretValue("made-up-" + "q" * 32)
VERIFIER = verifier_for(PASSWORD).reveal()


class Database:
    """The running landlord, and the commands its record's container ran."""

    def __init__(self, landlord):
        self.landlord = landlord
        self.docker = landlord.launches.docker
        self.exits, self.says = 0, b""
        self.docker.programs["sh"] = lambda root, arguments: (self.exits, self.says)

    def ask(self, resource=RECORD, verifier=VERIFIER, **more):
        body = {"resource": resource, "verifier": verifier}
        return self.landlord.ask(ROLE_PASSWORD_PATH, body, **more)

    def list(self, text):
        self.landlord.paths["clients"].write_text(LIST + text)


@pytest.fixture
def database(landlord):
    database = Database(landlord)
    database.list(record_table() + record_table("client-b"))
    return database
