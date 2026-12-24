"""A rotation of the record's password through the instance's real wiring, over the real Bitwarden
adapters on a fake SDK, and a made-up landlord and record: the landlord gives the record's role the
verifier it's asked for, and the record takes the value that verifier is of. Nothing here is real;
`tests/identity_and_secrets/record_rotation` rotates it on a real PostgreSQL."""

import base64
from dataclasses import replace

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from sds.identity_and_secrets.landlord_role_password import RolePassword, RolePasswordAnswer
from sds.identity_and_secrets.scram import verifier_for
from sds.identity_and_secrets.store import read
from sds.identity_and_secrets.values import SecretValue
from sds.instance.instance_secrets import client_of
from sds.instance.runner import Runner
from sds.instance.wiring import wire
from sds.intake.rotation_lane import RotationLane
from sds.orchestrator.conveyor import StepKind
from sds.watch_and_report.wait import WAIT
from tests.instance.run.conftest import CREDENTIAL, MADE_UP_PASSWORD, changed, unwrapped

OLD = SecretValue(MADE_UP_PASSWORD)
PASSES = 12


class MadeUpRole:
    """The record's role: what the landlord changes, and what a sign-in is checked against."""

    def __init__(self):
        self.verifier = verifier_for(OLD)
        self.asked = []

    def change(self, resource, verifier):
        self.asked.append((resource, verifier))
        self.verifier = verifier
        return RolePasswordAnswer(RolePassword.CHANGED)

    def signs_in(self, value):
        salt = base64.b64decode(self.verifier.reveal().split("$")[1].split(":")[1])
        taken = verifier_for(value, salt) == self.verifier
        return Answer.PASSED if taken else Answer.FAILED


@pytest.fixture
def role():
    return MadeUpRole()


@pytest.fixture
def wired_with(settings, outside, clock, role):
    """The instance wired over the made-up role, with these parts changed and the lane that finds a
    secret due as its only reporter."""

    def build(**parts):
        given = changed(outside, role_passwords=role, signs_in=role.signs_in, **parts)
        wired = wire(settings, given, clock=clock, credential=CREDENTIAL)
        [lane] = [each for each in wired.reporters if isinstance(unwrapped(each), RotationLane)]
        return replace(wired, reporters=(lane,))

    return build


@pytest.fixture
def run(clock, settings):
    """Passes of the runner, each past Watch and report's wait, until the one work is finished or
    the passes run out. Gives the work and whether it finished."""

    def run(wired):
        runner = Runner(wired, clock)
        for _ in range(PASSES):
            runner.one_pass()
            [work] = wired.works.works()
            if wired.orchestrator.step(work, clock()).kind is StepKind.FINISHED:
                return work, True
            clock.later(settings.value_of(WAIT) + 1)
        return work, False

    return run


@pytest.fixture
def rotated(settings, bitwarden, role, record):
    """Asserts that `work` gave the secret a new value the record alone takes, left nothing set
    aside, and that no entry holds a value."""

    def check(work):
        new = read(bitwarden.store(settings), client_of(settings), RECORD_PASSWORD).value
        assert new is not None and new != OLD
        assert (role.signs_in(new), role.signs_in(OLD)) == (Answer.PASSED, Answer.FAILED)
        assert not [e for e in bitwarden.sdk.held() if e.key.startswith("sds-temporary-")]
        for entry in record.entries(work):
            for value in (new, OLD, *(verifier for _, verifier in role.asked)):
                assert value.reveal() not in repr(entry)

    return check
