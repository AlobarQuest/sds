"""The lane that puts Change Manager's credential back, in the instance's real wiring, with Change
Manager's real check path in a made-up container: a folder the stand-in landlord places files in, as
the hosting keeps them, gone with the container. Change Manager's caller reads its credential there
and calls the instance's real web application. Nothing here is real, and nothing reaches the
network."""

import json
import secrets
from dataclasses import replace
from urllib.parse import urlsplit

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sds.change_manager.caller import Caller
from sds.change_manager.credential_check import credential_check_route
from sds.change_manager.sign_in_parts import CREDENTIAL_CHECK_PATH, LIVE_PATH
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.landlord_place import PLACE_PATH, PLACED_STATUS
from sds.identity_and_secrets.landlord_set import NAME_KEY, VALUE_KEY
from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.values import SecretValue
from sds.instance.credential_lane import CredentialLane
from sds.instance.credential_settings import CREDENTIAL_CHECK_EVERY
from sds.instance.outside_settings import CHANGE_MANAGER_CONTAINER, CHANGE_MANAGER_HOST
from sds.instance.serving import instance_application
from sds.instance.wiring import wire
from tests.change_manager.conftest import INSTANCE, ToTheApplication, to_the_instance
from tests.identity_and_secrets.landlord.conftest import StandInLandlord
from tests.instance.run.alerts.conftest import passes
from tests.instance.run.conftest import (
    MADE_UP_CREDENTIAL,
    changed,
    let_the_work_off_the_loop_finish,
    unwrapped,
)
from tests.instance.run.heartbeat.conftest import address as address
from tests.instance.run.heartbeat.conftest import beat, healthchecks, heartbeat, hub, placed
from tests.modules.running_commit.conftest import reply_with

__all__ = ["beat", "healthchecks", "heartbeat", "hub", "passes", "placed"]

CURRENT = SecretValue(MADE_UP_CREDENTIAL)


class Container:
    """Change Manager's container. `replaced` is a new one, with none of the files placed in the
    last."""

    def __init__(self, folder):
        self._folder = folder
        self._number = 0
        self.replaced()

    def replaced(self):
        self._number += 1
        self.files = self._folder / f"container-{self._number}"
        self.files.mkdir()

    @property
    def file(self):
        return self.files / "change-manager-credential"

    def place(self, name, value, mode=0o400):
        path = self.files / name
        path.unlink(missing_ok=True)
        path.write_text(value)
        path.chmod(mode)


class PlacingLandlord(StandInLandlord):
    """The stand-in landlord, whose placed secret is a file in the container. `after` is called
    after each place."""

    container: Container
    after = staticmethod(lambda: None)

    def _own(self, method, url, headers, body):
        reply = super()._own(method, url, headers, body)
        if urlsplit(url).path == PLACE_PATH and reply.status == PLACED_STATUS:
            asked = json.loads(body)
            self.container.place(asked[NAME_KEY], asked[VALUE_KEY])
            self.after()
        return reply

    @property
    def places(self):
        asked = [json.loads(each.body or b"") for each in self.sent if each.path == PLACE_PATH]
        return [each[VALUE_KEY] for each in asked]


class ReachesChangeManager:
    """Stands where the HTTPS sender stands: Change Manager's check path goes to its application,
    and its live health is well. `down` makes it answer nothing. `asked` is called at each check."""

    def __init__(self, host):
        self.host = host
        self.application = FastAPI()
        self.down = False
        self.asked = lambda: None
        self.checks = 0

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        parts = urlsplit(url)
        assert parts.netloc == self.host
        if self.down:
            raise TimeoutError
        if parts.path == LIVE_PATH:
            return reply_with({"build": None})
        assert (method, parts.path) == ("GET", CREDENTIAL_CHECK_PATH)
        self.checks += 1
        self.asked()
        response = TestClient(self.application).get(parts.path, headers=dict(headers))
        return Reply(response.status_code, response.content)


@pytest.fixture
def container(tmp_path):
    return Container(tmp_path)


@pytest.fixture
def landlord(container, settings):
    landlord = PlacingLandlord()
    landlord.container = container
    landlord.repositories[settings.value_of(CHANGE_MANAGER_CONTAINER)] = "change manager"
    return landlord


@pytest.fixture
def change_manager(settings):
    return ReachesChangeManager(settings.value_of(CHANGE_MANAGER_HOST))


@pytest.fixture
def credential():
    return ChangeManagerCredential([CURRENT.fingerprint])


@pytest.fixture
def joined(settings, outside, clock, credential, change_manager, container, heartbeat):
    """Wires the instance with `parts` changed, joins Change Manager to its web application, in
    place of the one it was joined to, and keeps only the lanes of type `lane`."""

    def build(lane=CredentialLane, credential=credential, **parts):
        reaches = Outbound(change_manager, sleep=lambda seconds: None)
        outside_parts = changed(outside, outbound=reaches, **parts)
        wired = wire(settings, outside_parts, clock=clock, credential=credential)
        application = instance_application(
            settings, wired, outside_parts, heartbeat, "1" * 40, clock=clock
        )

        class ThePlacedFile:
            """The file in the container there is now."""

            def read(self):
                return PlacedFile(container.file).read()

        caller = Caller(INSTANCE, to_the_instance(ToTheApplication(application)), ThePlacedFile())
        change_manager.instance = application
        change_manager.application = FastAPI()
        change_manager.application.include_router(credential_check_route(caller))
        kept = tuple(each for each in wired.reporters if isinstance(unwrapped(each), lane))
        assert kept
        return replace(wired, reporters=kept)

    return build


@pytest.fixture
def run(passes, clock, settings):
    """`run(wired)` gives a function that runs the lane once more: a pass that starts it, and one
    that takes its report, once the lane is due."""

    def start(wired):
        runner = passes(wired)

        def once():
            clock.later(settings.value_of(CREDENTIAL_CHECK_EVERY))
            runner.run()
            let_the_work_off_the_loop_finish()
            runner.run()

        return once

    return start


@pytest.fixture
def wrong():
    return f"made-up-wrong-{secrets.token_hex(16)}"
