"""One rotation of Change Manager's credential over the instance's real wiring, whose process a test
stops and starts again: what each process held in memory is gone, and the record, the store, and
Change Manager's container stay. Change Manager's caller reads the file the landlord placed and
calls the instance's real web application. Nothing here is real."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.rotation_record import is_a_switch
from sds.identity_and_secrets.store import read
from sds.identity_and_secrets.values import SecretValue
from sds.instance import serving
from sds.instance.change_manager_check import credential_taken
from sds.instance.credential_lane import CredentialLane
from sds.instance.instance_secrets import (
    CHANGE_MANAGER_CREDENTIAL,
    change_managers_credential,
    client_of,
    store_for,
    temporaries_for,
    writer_for,
)
from sds.instance.outside_settings import CHANGE_MANAGER_CREDENTIAL_SECRET, CHANGE_MANAGER_HOST
from sds.instance.runner import Runner
from sds.instance.web.wardens_paths import RETRIES
from sds.instance.web.wire import CREDENTIAL_HEADER
from sds.intake.rotation_lane import RotationLane
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Closed, Replied, Retried
from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.watch_and_report.wait import WAIT
from tests.instance.run.conftest import MADE_UP_CREDENTIAL, let_the_work_off_the_loop_finish
from tests.instance.run.credential.conftest import change_manager as change_manager
from tests.instance.run.credential.conftest import container as container
from tests.instance.run.credential.conftest import credential as credential
from tests.instance.run.credential.conftest import joined as joined
from tests.instance.run.credential.conftest import landlord as landlord
from tests.instance.run.heartbeat.conftest import address as address
from tests.instance.run.heartbeat.conftest import healthchecks as healthchecks
from tests.instance.run.heartbeat.conftest import heartbeat as heartbeat
from tests.instance.run.heartbeat.conftest import placed as placed
from tests.instance.run.test_rotation_wired import DueAges
from tests.orchestrator.close.conftest import WHO_CLOSED, KnowsOneToken

OLD = SecretValue(MADE_UP_CREDENTIAL)
WARDENS_TOKEN = SecretValue("made-up-wardens-token")
MAIN = "the secret"
TEMPORARY = "the temporary secret"
COPY = "the old value's copy"


class StoppedError(Exception):
    """This process stopped: nothing it does reaches anything any more."""


class Process:
    """One process's reach to the record and to Bitwarden, both cut once it `stopped`. `writes` is
    asked before each write, with which secret it writes."""

    def __init__(self, record, sdk, main_id, writes):
        self._record, self._sdk, self._main_id, self._writes = record, sdk, main_id, writes
        self.stopped = False

    def _check(self):
        if self.stopped:
            raise StoppedError

    def works(self):
        self._check()
        return self._record.works()

    def entries(self, work):
        self._check()
        return self._record.entries(work)

    def gists(self, gist, named=None):
        self._check()
        return self._record.gists(gist, named)

    def add(self, entry):
        self._check()
        self._record.add(entry)

    def __getattr__(self, name):
        self._check()
        asked = getattr(self._sdk, name)
        if name != "update":
            return asked

        def update(*given):
            self._writes(which(given[2], str(given[1]) == self._main_id))
            self._check()
            return asked(*given)

        return update


def which(key, is_the_main):
    if is_the_main:
        return MAIN
    return COPY if "_kept-" in key else TEMPORARY


class Rotating:
    """The rotation, the process that runs it, and Change Manager. `refused` names the secrets the
    store takes no write of once a new value was placed; `stop_before` names the one whose write
    this process stops right before."""

    def __init__(self, joined, settings, record, bitwarden, landlord, change_manager, clock):
        self._joined, self._settings, self._clock = joined, settings, clock
        self.record, self.bitwarden = record, bitwarden
        self.landlord, self.change_manager = landlord, change_manager
        self.refused, self.stop_before = set(), None
        self.main_id = settings.value_of(CHANGE_MANAGER_CREDENTIAL_SECRET)
        self._ages = DueAges(client_of(settings), clock())
        landlord.container.place(landlord.container.file.name, OLD.reveal())
        self.start()

    def _writes(self, secret):
        if not self.landlord.places:
            return
        if secret == self.stop_before:
            self.process.stopped = True
        if secret in self.refused:
            raise Exception("the made-up store takes no writes")

    def start(self):
        """A new process, after this one if there is one: it lists what the start lists."""
        settings, token = self._settings, self.bitwarden.token
        self.stop_before = None
        self.process = Process(self.record, self.bitwarden.sdk, self.main_id, self._writes)

        def sdk(api, identity) -> Any:
            return self.process

        store = store_for(settings, token, sdk=sdk)
        temporaries = temporaries_for(settings, token, sdk=sdk)
        self.credential = change_managers_credential(self.process, store, temporaries)
        self.wired = self._joined(
            (RotationLane, CredentialLane),
            credential=self.credential,
            ages=self._ages,
            record=self.process,
            store=store,
            temporaries=temporaries,
            writer=writer_for(settings, token, sdk=sdk),
        )
        self.runner = Runner(self.wired, self._clock)

    def restart(self):
        self.process.stopped = True
        let_the_work_off_the_loop_finish()
        self.start()

    def passes(self, most=30, until=lambda: False):
        """Passes, each past Watch and report's wait, until the work finished, is stuck, or
        `until`, or the passes run out. Whether it finished."""
        for _ in range(most):
            try:
                self.runner.one_pass()
            except StoppedError:
                return False
            let_the_work_off_the_loop_finish()
            if self.process.stopped or until():
                return False
            if self.finished:
                return True
            if self.stands.stuck is not None or self.stands.stopped is not None:
                return False
            self._clock.later(self._settings.value_of(WAIT) + 1)
        return False

    @property
    def work(self):
        [work] = self.record.works()
        return work

    @property
    def stands(self):
        place = where_it_stands(self.work, self.record.entries(self.work))
        assert place is not None
        return place

    @property
    def finished(self):
        return self.stands.finished

    @property
    def holds(self):
        """What Change Manager holds."""
        return SecretValue(self.landlord.container.file.read_text())

    @property
    def main(self):
        store = self.bitwarden.store(self._settings)
        value = read(store, client_of(self._settings), CHANGE_MANAGER_CREDENTIAL).value
        assert value is not None
        return value

    def temporaries(self, secret):
        """Each temporary secret of the kind `secret` the store holds."""
        held = [each for each in self.bitwarden.sdk.held() if "sds-temporary-" in each.key]
        return [each for each in held if which(each.key, False) == secret]

    @property
    def copies(self):
        return self.temporaries(COPY)

    def lose_the_temporary(self):
        [lost] = self.temporaries(TEMPORARY)
        del self.bitwarden.sdk.replies[str(lost.id)]

    def reaches(self):
        """Whether Change Manager's own check says the instance takes what it holds."""
        host = self._settings.value_of(CHANGE_MANAGER_HOST)
        outbound = Outbound(self.change_manager, sleep=lambda seconds: None)
        return credential_taken(host, outbound, timeout=5.0) is Answer.PASSED

    def retry(self):
        """The Warden's retry, past Release's time limit, through Change Manager: its call opens the
        instance's path with the credential it holds."""
        self._clock.later(self._settings.value_of(TIME_LIMIT_SETTING_OF[Stage.RELEASE]) + 1)
        headers = {
            CREDENTIAL_HEADER: self.holds.reveal(),
            "Authorization": f"Bearer {WARDENS_TOKEN.reveal()}",
        }
        before = len(self.of(Retried))
        sent = {"work": self.work, "round": self.stands.round}
        asked = TestClient(self.change_manager.instance).post(RETRIES, headers=headers, json=sent)
        assert (asked.status_code, asked.json()) == (200, {"taken": "stored"})
        assert len(self.of(Retried)) == before + 1

    def close(self):
        """The Warden closes the work where it stands."""
        place = self.stands
        closed = Closed(
            work=self.work, stage=place.stage, round=place.round, by=WHO_CLOSED, at=self._clock()
        )
        self.record.add(closed)

    def later(self, seconds):
        self._clock.later(seconds)

    def switches(self):
        """Each reply to a try of the switch, in order."""
        asked = {
            (each.round, each.name)
            for each in self.of(Called)
            if isinstance(each.call, ModuleCall) and is_a_switch(each.call)
        }
        return [each for each in self.of(Replied) if (each.round, each.name) in asked]

    def of(self, kind):
        return [each for each in self.record.entries(self.work) if type(each) is kind]


@pytest.fixture
def rotating(joined, settings, record, bitwarden, landlord, change_manager, clock, monkeypatch):
    def knows_the_warden(_settings, _outbound):
        return KnowsOneToken(WARDENS_TOKEN)

    monkeypatch.setattr(serving, "wardens_login_token_checker", knows_the_warden)
    return Rotating(joined, settings, record, bitwarden, landlord, change_manager, clock)
