"""A made-up npm registry, standing where the HTTPS sender stands, under the real outbound guard.
Nothing here reaches the real registry."""

import json

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.modules.npm_registry.reader import NpmRegistryReader
from tests.modules.running_commit.conftest import FakeApp

TIMEOUT = 5.0
# Distinctive, so a test can show it never reaches a reason.
MARKER = "zz-registry-marker-k3"


def latest(name: object = "left-pad", version: object = "1.3.0", **others: object) -> Reply:
    """The registry's reply for a dependency's latest version."""
    return Reply(200, json.dumps({"name": name, "version": version, **others}).encode())


@pytest.fixture
def registry():
    fake = FakeApp()
    fake.answer(latest())
    return fake


@pytest.fixture
def reader(registry):
    return NpmRegistryReader(Outbound(registry, sleep=lambda seconds: None), timeout=TIMEOUT)
