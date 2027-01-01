"""What the landlord's health and heartbeat are tested with: a made-up Healthchecks under the
outbound guard, and its address, made when the tests run and placed as a person places it."""

import json
import secrets

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.landlord.credential_times import times_beside
from sds.landlord.credentials import read_hashes
from sds.landlord.heartbeat import Heartbeat
from tests.landlord.conftest import (
    FakeSender,
    add_landlord_networks,
    check_all_but_the_firewall,
    outbound,
)

TAKEN = Reply(200, b"OK")


def place_address(path, address):
    path.unlink(missing_ok=True)
    path.write_text(address)
    path.chmod(0o400)


def health_of(landlord):
    status, body = landlord.ask("/health/ready", None, method="GET", credential="")
    return status, json.loads(body)


@pytest.fixture
def address():
    return f"https://healthchecks.example.test/ping/{secrets.token_hex(16)}"


@pytest.fixture
def checked(landlord):
    """A landlord whose every check but the firewall's has passed, and whose clients' credentials
    were made just now."""
    add_landlord_networks(landlord.launches.docker)
    check_all_but_the_firewall(landlord.served)
    hashes, now = landlord.paths["hashes"], landlord.launches.now()
    made = dict.fromkeys(read_hashes(hashes).values(), now.isoformat())
    times_beside(hashes).write_text(json.dumps(made))
    return landlord


@pytest.fixture
def heartbeat(tmp_path, address):
    """Builds a heartbeat to the placed address, and the sender that gives it `replies`."""

    def build(*replies, placed=address):
        path = tmp_path / "placed-address"
        if placed is not None:
            place_address(path, placed)
        sender = FakeSender(*replies)
        return Heartbeat(PlacedFile(path), outbound(sender)), sender

    return build
