"""House rule 2's rotation of Change Manager's credential through the instance's real wiring: the
lane finds the credential due, and one work makes, verifies, releases, and confirms it, over the
real Bitwarden adapters on a fake SDK, the real landlord caller over the stand-in landlord, and a
made-up Change Manager, which holds the value the landlord last placed and answers its credential
check by whether the instance takes that value. Nothing here is real."""

from dataclasses import dataclass, field, replace
from datetime import timedelta
from urllib.parse import urlsplit

import pytest

from sds.change_manager.credential_check import ANSWER_FIELD
from sds.change_manager.sign_in_parts import CREDENTIAL_CHECK_PATH
from sds.checks.result import Answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.landlord_place import PLACE_PATH
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.rotation_call import Step, Why
from sds.identity_and_secrets.secret_ages import Changed, ChangedAnswer
from sds.identity_and_secrets.store import read
from sds.identity_and_secrets.values import SecretValue
from sds.instance.instance_secrets import CHANGE_MANAGER_CREDENTIAL, client_of
from sds.instance.outside_settings import CHANGE_MANAGER_CONTAINER, CHANGE_MANAGER_HOST
from sds.instance.runner import Runner
from sds.instance.wiring import wire
from sds.intake.rotation_lane import RotationLane
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Replied, Stuck
from sds.orchestrator.stages import Stage
from sds.watch_and_report.wait import WAIT
from tests.instance.run.conftest import MADE_UP_CREDENTIAL, changed, unwrapped
from tests.modules.running_commit.conftest import reply_with

OLD = SecretValue(MADE_UP_CREDENTIAL)
PASSES = 12


class DueAges:
    """`secret` changed 91 days before `at`, past house rule 2's age, and each other one never is
    past it."""

    def __init__(self, client, at, secret=CHANGE_MANAGER_CREDENTIAL):
        self.client = client
        self.at, self.secret = at - timedelta(days=91), secret

    def changed_at(self, name):
        at = self.at if name == self.secret else self.at + timedelta(days=3650)
        return ChangedAnswer(name, Changed.AT, at=at)


@dataclass
class MadeUpChangeManager:
    """Change Manager as the instance reaches it. It holds the value the landlord last placed, or,
    with `takes` false, the one it started with. Its credential check asks the instance's listing
    whether that value opens the paths, as the real check's read of the instance does, unless
    `check` gives another reply; `health` is its live health's reply."""

    landlord: object
    credential: ChangeManagerCredential
    takes: bool = True
    check: Reply | None = None
    health: Reply = field(default_factory=lambda: reply_with({"build": None}))
    sent: list[tuple[str, str]] = field(default_factory=list)

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        host, path = urlsplit(url).netloc, urlsplit(url).path
        self.sent.append((host, path))
        if path != CREDENTIAL_CHECK_PATH:
            return self.health
        if self.check is not None:
            return self.check
        values = placed(self.landlord)
        held = values[-1] if self.takes and values else OLD
        answer = Answer.PASSED if self.credential.opens(held) else Answer.FAILED
        return reply_with({ANSWER_FIELD: answer.value})


@pytest.fixture
def change_manager(landlord, credential):
    return MadeUpChangeManager(landlord, credential)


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
    [lane] = [each for each in wired.reporters if isinstance(unwrapped(each), RotationLane)]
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
    rotating, clock, settings, bitwarden, landlord, credential, change_manager, record
):
    work, finished = run(rotating, clock, settings)

    assert finished
    new = held(settings, bitwarden)
    assert new != OLD
    assert placed(landlord)[-1] == new
    assert credential.opens(new)
    assert not credential.opens(OLD)
    assert temporaries_left(bitwarden) == []
    assert (settings.value_of(CHANGE_MANAGER_HOST), CREDENTIAL_CHECK_PATH) in change_manager.sent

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


def switches(record, work):
    """Each switch's reply data, in order."""
    return [
        entry.reply.data
        for entry in record.entries(work)
        if type(entry) is Replied and entry.call_name == Step.SWITCH.value
    ]


def put_back(rotating, clock, settings, bitwarden, landlord, credential, record, why):
    """Runs the work, which never finishes: each round's switch placed its new value, the check
    named `why` failed, and the old value was placed again at once, so the instance takes the old
    value alone. No step deleted the old value's copy."""
    work, finished = run(rotating, clock, settings)

    assert not finished
    assert held(settings, bitwarden) == OLD
    values = placed(landlord)
    assert values
    assert len(values) % 2 == 0
    switched = switches(record, work)
    assert switched
    assert all(why.value in data for data in switched)
    assert values[1::2] == [OLD] * (len(values) // 2)
    assert all(value != OLD for value in values[::2])
    assert credential.opens(OLD)
    assert not any(credential.opens(value) for value in values[::2])
    asked = [entry.call_name for entry in record.entries(work) if type(entry) is Replied]
    assert Step.DELETE_KEPT.value not in asked
    assert temporaries_left(bitwarden)


def test_change_manager_unhealthy_at_release_puts_the_old_value_back(
    rotating, clock, settings, bitwarden, landlord, credential, change_manager, record
):
    change_manager.health = reply_with({"error": "made-up"}, status=500)

    put_back(rotating, clock, settings, bitwarden, landlord, credential, record, Why.NOT_HEALTHY)


def test_change_manager_that_kept_the_old_value_fails_its_check_and_the_old_value_is_put_back(
    rotating, clock, settings, bitwarden, landlord, credential, change_manager, record
):
    change_manager.takes = False

    put_back(rotating, clock, settings, bitwarden, landlord, credential, record, Why.NEW_REFUSED)


@pytest.mark.parametrize(
    "check",
    [
        reply_with({ANSWER_FIELD: Answer.COULDNT_CHECK.value}),
        reply_with({ANSWER_FIELD: Answer.PASSED.value}, status=503),
        reply_with({ANSWER_FIELD: Answer.PASSED.value, "more": 1}),
        Reply(200, b"not json"),
    ],
    ids=["couldn't check", "a 503", "another field", "not JSON"],
)
def test_a_credential_check_that_couldnt_check_never_passes(
    rotating, clock, settings, bitwarden, landlord, credential, change_manager, record, check
):
    """Neither the new value nor the old one, placed again, is known to be taken: the work is stuck,
    the secret holds the old value, and the instance takes either."""
    change_manager.check = check

    work, finished = run(rotating, clock, settings)

    assert not finished
    [stuck] = [entry for entry in record.entries(work) if type(entry) is Stuck]
    assert stuck.stage is Stage.RELEASE
    assert Why.PATHS_COULDNT_CHECK.value in switches(record, work)[0]
    new, back = placed(landlord)
    assert back == held(settings, bitwarden) == OLD
    assert credential.opens(OLD) and credential.opens(new)
