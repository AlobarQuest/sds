"""The client's mark that an exposed credential SDS can't rotate is rotated, on `POST /answers`.
The record is the PostgreSQL one, holding one notice. Every name and value here is made up."""

import secrets
from datetime import UTC, datetime

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.exposures import Exposed, MarkedRotated, exposure_work
from sds.orchestrator.stages import Stage

AT = datetime(2026, 12, 18, 9, tzinfo=UTC)


@pytest.fixture
def exposed(record):
    """A notice of the model's credential, exposed, with a new name in each test."""
    work = exposure_work("client-made-up", f"found in made-up log {secrets.token_hex(6)}")
    entry = Exposed(
        work=work,
        stage=Stage.INTAKE,
        round=1,
        by=Actor(ActorKind.MODULE, "the secret store module"),
        at=AT,
        client="client-made-up",
        secret="model_secret",
        fact="found in a made-up log",
    )
    record.add(entry)
    return entry


@pytest.fixture
def mark_body(exposed):
    """The mark of the notice, with any field changed."""
    body = {"exposure": exposed.work, "answer": "rotated"}
    return lambda **changes: body | changes


@pytest.fixture
def marks(record, exposed):
    """The marks the notice holds."""
    return lambda: [entry for entry in record.entries(exposed.work) if type(entry) is MarkedRotated]
