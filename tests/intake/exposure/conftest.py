"""An exposed credential SDS can't rotate, reported through Intake's door, and the lane that raises
it, over a record in memory. Every name here is made up; the secrets are the inventory's names."""

from datetime import UTC, datetime, timedelta

import pytest

from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL, MODEL_SECRET
from sds.intake.exposure import ExposureFact, an_exposure
from sds.intake.exposure_lane import ExposureLane
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.exposures import MarkedRotated, exposure_of
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.orchestrator.conftest import InMemoryRecord

CLIENT = "client-made-up"
THE_CLIENT = Client(name=CLIENT, identification="a passkey")
PORTFOLIO = Portfolio(
    THE_CLIENT, [Member(name=name, client=THE_CLIENT) for name in ("member-1", "member-2")]
)
NOW = datetime(2026, 12, 18, 9, tzinfo=UTC)
A_DAY = timedelta(days=1)
STORE = Actor(ActorKind.MODULE, "the secret store module")
INSTANCE = Actor(ActorKind.INSTANCE, "instance-made-up")
PERSON = Actor(ActorKind.PERSON_AT_THE_CLIENT, "a-login-made-up")
CANT_ROTATE = MODEL_SECRET
ROTATES = CHANGE_MANAGER_CREDENTIAL


@pytest.fixture
def record():
    return InMemoryRecord()


@pytest.fixture
def report(record):
    """Reports a fact through the door, with any field changed, given the client's members, and
    gives Intake's answer."""

    def report(members=PORTFOLIO, **changes):
        fact = {
            "client": CLIENT,
            "secret": CANT_ROTATE,
            "fact": "found in a made-up log",
            "by": STORE,
            "at": NOW,
        } | changes
        return an_exposure(record, members, ExposureFact(**fact))

    return report


class MadeUpWarden:
    """Takes each alert the lane raises, and says it was sent unless `sends` is false."""

    def __init__(self):
        self.raised = []
        self.sends = True

    def __call__(self, report):
        self.raised.append(report)
        return self.sends


@pytest.fixture
def warden():
    return MadeUpWarden()


class SettableStop:
    def __init__(self):
        self.switch = Switch.CLEAR

    def ask(self, stage):
        return self.switch


@pytest.fixture
def stop():
    return SettableStop()


@pytest.fixture
def lane(record, warden, stop):
    """The lane over the record, raising every day to the made-up Warden, with any field changed."""
    return lambda **changes: ExposureLane(
        **(
            {
                "works": record,
                "by": INSTANCE,
                "raise_to_warden": warden,
                "stop": stop,
                "every": A_DAY,
            }
            | changes
        )
    )


@pytest.fixture
def mark(record):
    """The client's mark on the notice `work`."""

    def mark(work, by=PERSON):
        record.add(MarkedRotated(work=work, stage=Stage.INTAKE, round=1, by=by, at=NOW))

    return mark


@pytest.fixture
def exposure(record):
    return lambda work: exposure_of(work, record.entries(work))
