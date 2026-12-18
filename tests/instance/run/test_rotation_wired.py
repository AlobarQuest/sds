"""House rule 2's rotation of Change Manager's credential through the instance's real wiring: the
lane finds the credential due, and one work makes, verifies, releases, and confirms it, over the
real Bitwarden adapters on a fake SDK, the real landlord caller over the stand-in landlord, and a
made-up Change Manager's health. Nothing here is real."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.landlord_place import PLACE_PATH
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.rotation_call import Step, Why
from sds.identity_and_secrets.secret_ages import Changed, ChangedAnswer
from sds.identity_and_secrets.store import read
from sds.identity_and_secrets.values import SecretValue
from sds.instance.instance_secrets import CHANGE_MANAGER_CREDENTIAL, client_of
from sds.instance.outside_settings import CHANGE_MANAGER_CONTAINER
from sds.instance.runner import Runner
from sds.instance.wiring import wire
from sds.intake.rotation_lane import RotationLane
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Replied
from sds.watch_and_report.wait import WAIT
from tests.instance.run.conftest import MADE_UP_CREDENTIAL, changed
from tests.modules.running_commit.conftest import FakeApp, reply_with

OLD = SecretValue(MADE_UP_CREDENTIAL)
PASSES = 12


class DueAges:
    """Change Manager's credential changed 91 days before `at`: past house rule 2's age."""

    def __init__(self, client, at):
        self.client = client
        self.at = at - timedelta(days=91)

    def changed_at(self, name):
        return ChangedAnswer(name, Changed.AT, at=self.at)


@pytest.fixture
def change_manager():
    """Change Manager's health: live."""
    fake = FakeApp()
    fake.answer(reply_with({"build": None}))
    return fake


@pytest.fixture
def credential():
    return ChangeManagerCredential([OLD.fingerprint])


@pytest.fixture
def rotating(settings, outside, clock, landlord, change_manager, credential):
    """The instance wired with the lane finding the credential due; its only reporter is that lane.
    The landlord's list holds Change Manager's container."""
    landlord.repositories[settings.value_of(CHANGE_MANAGER_CONTAINER)] = "change manager"
    parts = changed(
        outside,
        ages=DueAges(client_of(settings), clock()),
        outbound=Outbound(change_manager, sleep=lambda seconds: None),
    )
    wired = wire(settings, parts, clock=clock, credential=credential)
    [lane] = [reporter for reporter in wired.reporters if isinstance(reporter, RotationLane)]
    return replace(wired, reporters=(lane,))


def run(wired, clock, settings):
    """Passes of the runner, each past Watch and report's wait, until the one work is finished or
    the passes run out. Gives the work and whether it finished."""
    runner = Runner(wired, clock)
    for _ in range(PASSES):
        runner.one_pass()
        [work] = wired.works.works()
        if wired.orchestrator.step(work, clock()).kind is StepKind.FINISHED:
            return work, True
        clock.later(settings.value_of(WAIT) + 1)
    return work, False


def placed(landlord):
    """Each value the landlord was asked to place, in order."""
    sent = [each for each in landlord.sent if each.path == PLACE_PATH]
    return [SecretValue(each.json["value"]) for each in sent]


def held(settings, bitwarden):
    answer = read(bitwarden.store(settings), client_of(settings), CHANGE_MANAGER_CREDENTIAL)
    assert answer.value is not None
    return answer.value


def temporaries_left(bitwarden):
    return [data for data in bitwarden.sdk.held() if data.key.startswith("sds-temporary-")]


def test_a_due_credential_is_rotated_end_to_end(
    rotating, clock, settings, bitwarden, landlord, credential, record
):
    work, finished = run(rotating, clock, settings)

    assert finished
    new = held(settings, bitwarden)
    assert new != OLD
    assert placed(landlord)[-1] == new
    assert credential.opens(new)
    assert not credential.opens(OLD)
    assert temporaries_left(bitwarden) == []

    entries = record.entries(work)
    calls = [entry.call for entry in entries if type(entry) is Called]
    rotations = [call for call in calls if isinstance(call, ModuleCall)]
    assert {call.module for call in rotations} == {SECRET_STORE}
    assert len([call for call in rotations if call.may_delete]) == 2
    replies = {entry.call_name: entry.reply for entry in entries if type(entry) is Replied}
    for call in rotations:
        reply = replies[call.name]
        assert (reply.acted_on, reply.deleted) == (call.may_act_on, call.may_delete)
    for entry in record.entries(work):
        shown = repr(entry)
        assert new.reveal() not in shown
        assert OLD.reveal() not in shown


def test_change_manager_unhealthy_at_release_puts_the_old_value_back(
    rotating, clock, settings, bitwarden, landlord, credential, change_manager, record
):
    change_manager.answer(reply_with({"error": "made-up"}, status=500))

    work, finished = run(rotating, clock, settings)

    assert not finished
    assert held(settings, bitwarden) == OLD
    # Each round's switch placed its new value, and the old value was placed again at once.
    values = placed(landlord)
    assert values
    assert len(values) % 2 == 0
    switched = [
        entry.reply.data
        for entry in record.entries(work)
        if type(entry) is Replied and entry.call_name == Step.SWITCH.value
    ]
    assert switched
    assert all(Why.NOT_HEALTHY.value in data for data in switched)
    assert values[1::2] == [OLD] * (len(values) // 2)
    assert all(value != OLD for value in values[::2])
    assert credential.opens(OLD)
    assert not any(credential.opens(value) for value in values[::2])
