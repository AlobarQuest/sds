"""The place ask's made-up container, secret's name, and value, and the ask itself. Nothing here is
real."""

import pytest

from sds.identity_and_secrets.values import SecretValue

# The landlord's name for one of the client's containers, on the stand-in's list for the client.
CONTAINER = "client-a-change-manager"
SECRET_NAME = "change-manager-credential"
# Joined when the tests run, so no file holds the whole value a test looks for.
VALUE = "-".join(("made", "up", "placed", "secret", "w5"))


@pytest.fixture
def landlord(landlord):
    landlord.repositories[CONTAINER] = "not a repository: the stand-in's list of names"
    return landlord


@pytest.fixture
def place(caller):
    """Asks `caller` to place `value` as the secret `name` in the container named `container`."""

    def asked(
        container: object = CONTAINER, name: object = SECRET_NAME, value: object = None
    ):
        return caller.place_secret(container, name, SecretValue(VALUE) if value is None else value)

    return asked
