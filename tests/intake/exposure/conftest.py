"""An exposed credential SDS can't rotate, reported through Intake's door, and the lane that raises
it, over a record in memory. Every name here is made up; the secrets are the inventory's names."""

from datetime import UTC, datetime, timedelta

import pytest

from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL, MODEL_SECRET
from sds.intake.exposure_lane import ExposureLane
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import WhyRotate
from sds.orchestrator.exposures import MarkedRotated, exposure_of
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import InMemoryRecord

CLIENT = "client-made-up"
THE_CLIENT = Client(name=CLIENT, identification="a passkey")
PORTFOLIO = Portfolio(THE_CLIENT, [Member(name="member-1", client=THE_CLIENT)])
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
    """Reports a fact through the door, with any field changed, and gives Intake's answer."""

    def report(**changes):
        fact = {
            "client": CLIENT,
            "secret": CANT_ROTATE,
            "why": WhyRotate.EXPOSED,
            "fact": "found in a made-up log",
            "by": STORE,
            "at": NOW,
        } | changes
        return a_secret_to_rotate(record, RotationFact(**fact))

    return report


@pytest.fixture
def lane(record):
    """The lane over the record, raising every day, with any field changed."""
    return lambda **changes: ExposureLane(
        **({"works": record, "by": INSTANCE, "every": A_DAY} | changes)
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
