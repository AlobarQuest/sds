"""Both rotations of the secrets SDS makes, through the instance's real wiring, for an exposure
reported while another rotation of the same secret is open: a made-up Change Manager, landlord, and
record's role, which each take the value they're given. Nothing here is real."""

from dataclasses import dataclass

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.inventory import RECORD_PASSWORD, ROTATED
from sds.identity_and_secrets.landlord_role_password import (
    Refusal,
    RolePassword,
    RolePasswordAnswer,
)
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.rotation_call import Step
from sds.identity_and_secrets.rotation_record import new_value_made
from sds.identity_and_secrets.store import read
from sds.instance.instance_secrets import client_of
from sds.instance.outside_settings import CHANGE_MANAGER_CONTAINER
from sds.instance.settings import Settings
from sds.instance.wiring import Outside, wire
from sds.intake.exposure_report import ExposureReported, report_an_exposure
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Called, Closed, Stuck, WhyRotate
from sds.orchestrator.place import where_it_stands
from sds.watch_and_report.wait import WAIT
from tests.instance.run.alerts.conftest import Passes
from tests.instance.run.conftest import Clock, RecordOfWork, changed
from tests.instance.run.record_password.conftest import MadeUpRole
from tests.instance.run.test_rotation_wired import OLD, MadeUpChangeManager
from tests.modules.running_commit.conftest import reply_with

MODULE = Actor(ActorKind.MODULE, "the secret store module")
WARDEN = Actor(ActorKind.WARDEN, "a made-up Warden")
PASSES = 30


class BreakableRole(MadeUpRole):
    """A role whose changes, while `broken`, are said to be made and aren't, and then are refused,
    so a rotation can't say that the old value is back."""

    broken, unmade = False, 0

    def change(self, resource, verifier):
        if not self.broken:
            return super().change(resource, verifier)
        self.unmade += 1
        if self.unmade == 1:
            return RolePasswordAnswer(RolePassword.CHANGED)
        return RolePasswordAnswer(RolePassword.REFUSED, Refusal.NOT_ON_THE_LIST)


@dataclass
class Instance:
    """An instance that rotates `secret`, with its record."""

    secret: str
    settings: Settings
    outside: Outside
    clock: Clock
    role: BreakableRole
    change_manager: MadeUpChangeManager
    credential: ChangeManagerCredential

    def __post_init__(self):
        self.start()

    def start(self):
        """A new process on the same record, which holds nothing in memory."""
        self.wired = wire(self.settings, self.outside, clock=self.clock, credential=self.credential)
        self.passes = Passes(self.wired, self.clock)

    @property
    def record(self):
        record = self.outside.record
        assert isinstance(record, RecordOfWork)
        return record

    def scheduled(self):
        """A rotation of the secret for its age, which nothing has stepped."""
        fact = RotationFact(
            client=client_of(self.settings).name,
            secret=self.secret,
            why=WhyRotate.PAST_ITS_AGE,
            fact=f"{self.secret} past a made-up age",
            by=MODULE,
            at=self.clock(),
        )
        return a_secret_to_rotate(self.record, client_of(self.settings), fact).work

    def report(self, by="a made-up Warden"):
        """The Warden's report that the secret is exposed, a second after what came before."""
        self.clock.later(1)
        client = client_of(self.settings)
        given = ExposureReported(
            client=client.name,
            secret=self.secret,
            member=None,
            by=by,
            at=self.clock(),
        )
        return report_an_exposure(self.record, client, self.outside.members, given).answer

    def run_until(self, there):
        for _ in range(PASSES):
            if there():
                return
            self.passes.run()
            self.clock.later(self.settings.value_of(WAIT) + 1)
        raise AssertionError("the works never got there")

    def place(self, work):
        return where_it_stands(work, self.record.entries(work))

    def is_finished(self, work):
        place = self.place(work)
        return place is not None and place.finished

    def asked(self, work):
        """The names of what the work asked the secret store, in order."""
        return [each.call.name for each in self.record.entries(work) if type(each) is Called]

    def made(self, work):
        """The fingerprint of the value the work made."""
        return new_value_made(work, self.record.entries(work))

    def is_stuck(self, work):
        return any(type(each) is Stuck for each in self.record.entries(work))

    def breaks(self, broken):
        """Whether what uses the secret takes no new value, and doesn't say so."""
        self.role.broken = broken
        self.change_manager.check = reply_with({}, status=503) if broken else None

    def until_stuck(self, work):
        self.step_until_asked(work, Step.KEEP)
        self.breaks(True)
        self.run_until(lambda: self.is_stuck(work))

    def step_until_asked(self, work, step):
        for _ in range(100):
            if step.value in self.asked(work):
                return
            self.wired.orchestrator.step(work, self.clock())
        raise AssertionError("the work never asked for the step")

    def closed(self, work):
        """The Warden's close of the stuck work."""
        place = self.place(work)
        assert place is not None
        entry = Closed(work=work, stage=place.stage, round=place.round, by=WARDEN, at=self.clock())
        self.record.add(entry)

    def value(self):
        found = read(self.outside.store, self.outside.store.client, self.secret).value
        assert found is not None
        return found

    def takes(self, value):
        """Whether what uses the secret takes `value` now."""
        if self.secret == RECORD_PASSWORD:
            return self.role.signs_in(value) is Answer.PASSED
        return self.credential.opens(value)

    def order(self):
        """The works, in the order each asked for something, with a work named once for each run of
        its asks: two works that act at once show one of them twice."""
        asks = [each.work for each in self.record.kept if type(each) is Called]
        return [work for number, work in enumerate(asks) if asks[number - 1 : number] != [work]]


@pytest.fixture(params=ROTATED)
def secret(request):
    return request.param


@pytest.fixture
def instance(secret, settings, outside, clock, landlord):
    landlord.repositories[settings.value_of(CHANGE_MANAGER_CONTAINER)] = "change manager"
    credential, role = ChangeManagerCredential([OLD.fingerprint]), BreakableRole()
    change_manager = MadeUpChangeManager(landlord, credential)
    parts = changed(
        outside,
        outbound=Outbound(change_manager, sleep=lambda seconds: None),
        role_passwords=role,
        signs_in=role.signs_in,
    )
    return Instance(secret, settings, parts, clock, role, change_manager, credential)
