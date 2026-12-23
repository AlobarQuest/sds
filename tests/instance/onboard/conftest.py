"""The onboarding command, run on a made-up instance settings file and footprint file, with a member
record in memory, a fake landlord, and fake readers. Every name and value here is made up."""

import json

import pytest
import structlog

from sds.instance.onboard_member import main
from sds.members_and_directives.onboard import Onboarding
from sds.members_and_directives.readiness_checks import Readers
from tests.instance.start.conftest import values
from tests.members_and_directives.onboarding.conftest import (
    FOOTPRINT,
    NOW,
    PERSON,
    FakeLandlord,
)
from tests.members_and_directives.readiness.conftest import (
    FakeApp,
    FakeDeploys,
    FakePush,
    FakeRepository,
)
from tests.record.conftest import InMemoryMemberRecord

__all__ = ["values"]


@pytest.fixture(autouse=True)
def structlog_as_it_was():
    """`main` configures structlog for the process; each test leaves it as it found it."""
    yield
    structlog.reset_defaults()


@pytest.fixture
def settings_file(tmp_path, values):
    path = tmp_path / "settings.toml"
    path.write_text("".join(f"{name} = {value}\n" for name, value in values.items()))
    return path


@pytest.fixture
def record():
    return InMemoryMemberRecord()


@pytest.fixture
def landlord():
    return FakeLandlord()


@pytest.fixture
def onboarding(tmp_path, settings_file, record, landlord, capsys):
    """Runs the command on `footprint`'s text, as `by`; gives its exit code and its last log
    line."""

    def run(footprint=FOOTPRINT, by=PERSON, adds_to=record):
        path = tmp_path / "footprint.toml"
        path.write_text(footprint)
        app = FakeApp()
        readers = Readers(
            FakeRepository(),
            app.read_running_commit,
            app.read_health,
            app.read_https,
            FakePush().ran,
            FakeDeploys().before,
        )

        def parts_of(settings, clock):
            return Onboarding(adds_to, landlord, lambda footprint: readers)

        argv = ["--settings", str(settings_file), "--footprint", str(path), "--by", by]
        code = main(argv, parts_of=parts_of, now=lambda: NOW)
        return code, json.loads(capsys.readouterr().out.strip().splitlines()[-1])

    return run
