"""A made-up npm registry, standing where the HTTPS sender stands, under the real outbound guard.
Nothing here reaches the real registry."""

import json

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.modules.github.installed import LockedDependency
from sds.modules.npm_registry.advisories import batches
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


def advisories(*found: object, name: str = "left-pad") -> Reply:
    """The registry's bulk advisory reply: each advisory found for the asked version of `name`."""
    return Reply(200, json.dumps({name: list(found)} if found else {}).encode())


def one(reader, name: str, installed: str):
    """What the advisories say of the one dependency, asked in a batch of its own."""
    dependency = LockedDependency(name, installed)
    [batch] = batches([dependency])
    return reader.advisories(batch)[dependency]


def published(*versions: str, name: object = "left-pad") -> Reply:
    """The registry's abbreviated document for `name`, listing its published versions."""
    body = {"name": name, "versions": {version: {} for version in versions}}
    return Reply(200, json.dumps(body).encode())
