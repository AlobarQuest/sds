"""The npm lane alone, in the made-up instance of `tests/instance/run/conftest.py`, over a made-up
npm registry that holds advisories. Nothing here reaches the network."""

import json
from dataclasses import replace

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.instance.reporting import SaysWhereItLooked
from sds.instance.wiring import wire
from sds.intake.npm_updates import NpmReporter
from tests.instance.run.alerts.conftest import passes
from tests.instance.run.conftest import CREDENTIAL, named, unwrapped

__all__ = ["passes"]

EVERY = 6 * 60 * 60
BULK = "/-/npm/v1/security/advisories/bulk"


class Registry:
    """The npm registry: each dependency is at its latest release. `found` holds each vulnerable
    one's advisories, by name, and `published` its versions. `fails` fails the advisory read."""

    def __init__(self):
        self.found = {}
        self.published = {}
        self.fails = False

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        path = url.partition("registry.npmjs.org")[2]
        if path == BULK:
            return Reply(500, b"") if self.fails else self.said(self.found)
        name = path.removeprefix("/").removesuffix("/latest")
        if path.endswith("/latest"):
            return self.said({"name": name, "version": "1.3.0"})
        return self.said({"name": name, "versions": dict.fromkeys(self.published[name], {})})

    def said(self, body):
        return Reply(200, json.dumps(body).encode())


@pytest.fixture
def npm():
    return Registry()


@pytest.fixture
def looks(settings, outside, clock, npm):
    """The instance with the npm lane alone, over the made-up registry."""
    outbound = Outbound(npm, sleep=lambda seconds: None)
    wired = wire(settings, replace(outside, outbound=outbound), clock=clock, credential=CREDENTIAL)
    lane = unwrapped(wired.reporters[0])
    assert isinstance(lane, NpmReporter)
    return replace(wired, reporters=named(SaysWhereItLooked(lane)))


def vulnerable(severity="high"):
    return [{"id": 7, "vulnerable_versions": "*", "severity": severity}]
