"""Change Manager's caller under test, over the outbound guard, with a made-up instance in place of
the HTTPS sender, or with the real instance's web application.

The made-up instance gives the reply a test sets and keeps each request it's handed. The real one is
`sds.instance.web.application.web_application`, built from its inputs as `tests/instance/web/`
builds it: a login checker that knows one token, Change Manager's credential, an in-memory record
that lists its works, the client's members, and a clock. Each request the guard sends goes to it
through FastAPI's test client, so nothing reaches a network.

Change Manager's settings are written to a configuration file of made-up values, with a line
changed or left out where a test says.

Every secret here is made when the tests run, and no file holds one.
"""

import json
import secrets
from dataclasses import dataclass, field

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from sds.change_manager.caller import Caller
from sds.change_manager.settings import CHANGE_MANAGER_ADDRESS
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.login_settings import CHANGE_MANAGER, LOGIN_SERVICE, PUBLISHED_KEYS
from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.values import SecretValue, fingerprint_of
from sds.instance.web.application import web_application
from sds.instance.web.record_reply import reply_of
from sds.modules.alert_hub.sender import AlertSender
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.member_entries import MemberName
from sds.record.read_the_record import ShownVersion, ShownWork
from sds.record.samples import VERSION
from tests.decide.conftest import KnowsOneToken, proposed, requested
from tests.identity_and_secrets.conftest import AUDIENCE, ISSUER, KEYS_ADDRESS
from tests.instance.conftest import HOST as ALERTS_HOST
from tests.instance.conftest import MADE_UP_TOKEN, MadeUpAlertHub
from tests.instance.web.conftest import BUILD, UNUSED_DATABASE, ErrorSetup
from tests.orchestrator.conftest import Flow, InMemoryRecord
from tests.record.reading.conftest import PORTFOLIO

INSTANCE = "instance.example.test"
WORK = "work-made-up-1"


@dataclass
class MadeUpInstance:
    """Stands where the HTTPS sender stands. Gives `reply` to every request, or raises `raises`."""

    reply: Reply = field(default_factory=lambda: Reply(200, b"{}"))
    raises: Exception | None = None
    sent: list[tuple[str, str, dict, bytes | None]] = field(default_factory=list)

    def __call__(self, method, url, headers, body, timeout):
        self.sent.append((method, url, dict(headers), body))
        if self.raises is not None:
            raise self.raises
        return self.reply

    def replies(self, status, body):
        """Give `body`, as JSON unless it's bytes, with `status`."""
        self.reply = Reply(status, body if type(body) is bytes else json.dumps(body).encode())


@pytest.fixture
def token():
    return SecretValue(f"made-up-token-{secrets.token_hex(16)}")


@pytest.fixture
def credential_text():
    return f"made-up-credential-{secrets.token_hex(16)}"


@pytest.fixture
def credential(credential_text):
    return SecretValue(credential_text)


@pytest.fixture
def instance():
    return MadeUpInstance()


@pytest.fixture
def caller(instance, credential):
    return Caller(INSTANCE, Outbound(instance, sleep=lambda seconds: None), credential)


def shown_work(work=WORK, version=VERSION):
    """A work at Decide with one proposal version the client may answer, as the read shows it."""
    return ShownWork(
        work=work,
        member=MemberName(client="client-1", name="member-1"),
        entries=(),
        place=None,
        versions=(
            ShownVersion(
                number=1, content=version.content(), fingerprint=fingerprint(version), refusal=None
            ),
        ),
    )


@pytest.fixture
def read_body():
    """The read's 200 body for one work, as the instance makes it, for a test to change."""
    return json.loads(json.dumps(reply_of((shown_work(),))))


# The real instance's.


class ListsItsWorks(InMemoryRecord):
    """The in-memory record, which also lists every work it holds, as the read route needs."""

    def works(self):
        return tuple(dict.fromkeys(entry.work for entry in self.kept))


class ToTheApplication:
    """Stands where the HTTPS sender stands, and hands each request to the web application."""

    def __init__(self, application):
        self.client = TestClient(application, base_url=f"https://{INSTANCE}")

    def __call__(self, method, url, headers, body, timeout):
        assert url.startswith(f"https://{INSTANCE}/")
        path = url.removeprefix(f"https://{INSTANCE}")
        response = self.client.request(
            method, path, headers=dict(headers), content=body, follow_redirects=False
        )
        return Reply(response.status_code, response.content)


@pytest.fixture
def record():
    return ListsItsWorks()


@pytest.fixture
def at_decide(record):
    """Run a work to Decide on the record, with `version` as its proposal version 1."""

    def run(work, version=VERSION):
        flow = Flow()
        flow.work = work
        flow.record = record
        flow.record.add(requested(flow))
        flow.run_to(Stage.PROPOSE)
        flow.record.add(proposed(flow, version=version))
        flow.run_to(Stage.DECIDE)
        return flow

    return run


@pytest.fixture
def real_caller(record, token, credential_text):
    """The caller, over the guard, to the real web application on `record`."""
    alerts = AlertSender(
        ALERTS_HOST,
        SecretValue(MADE_UP_TOKEN),
        Outbound(MadeUpAlertHub(), sleep=lambda seconds: None),
        timeout=5.0,
    )
    application = web_application(
        BUILD,
        create_engine(UNUSED_DATABASE),
        alerts,
        ErrorSetup(),
        checker=KnowsOneToken(token),
        wardens_checker=KnowsOneToken(SecretValue(f"made-up-other-{secrets.token_hex(16)}")),
        credential=ChangeManagerCredential([fingerprint_of(credential_text)]),
        record=record,
        members=lambda: PORTFOLIO,
        clock=lambda: max(entry.at for entry in record.kept),
    )
    outbound = Outbound(ToTheApplication(application), sleep=lambda seconds: None)
    return Caller(INSTANCE, outbound, SecretValue(credential_text))


# Change Manager's settings.

CHANGE_MANAGER_ADDRESS_VALUE = "https://change-manager.example.test/signed-in/"


def good_setting_lines():
    """Change Manager's settings as a configuration file says them, each value made up, as TOML."""
    return {
        LOGIN_SERVICE.name: f'"{ISSUER}"',
        PUBLISHED_KEYS.name: f'"{KEYS_ADDRESS}"',
        CHANGE_MANAGER.name: f'"{AUDIENCE}"',
        CHANGE_MANAGER_ADDRESS.name: f'"{CHANGE_MANAGER_ADDRESS_VALUE}"',
    }


@pytest.fixture
def settings_file(tmp_path):
    """A configuration file of the good lines, with `changes` (a value as TOML writes it), and
    without each name in `left_out`. Gives the file's path."""

    def write(left_out=(), **changes):
        lines = {
            name: value
            for name, value in (good_setting_lines() | changes).items()
            if name not in left_out
        }
        path = tmp_path / "change-manager.toml"
        path.write_text("".join(f"{name} = {value}\n" for name, value in lines.items()))
        return path

    return write
