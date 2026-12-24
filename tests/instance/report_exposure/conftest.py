"""The Warden's report of an exposed secret, run as the command on a made-up instance settings file,
with a record in memory and a stop the test sets. Every name and value here is made up; the secrets
are the inventory's names."""

import json
from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
import structlog

from sds.instance.report_exposure import main
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.orchestrator.stop import Switch
from tests.instance.start.conftest import values
from tests.orchestrator.conftest import InMemoryRecord

__all__ = ["values"]

NOW = datetime(2026, 12, 23, 9, tzinfo=UTC)
WARDEN = "a made-up Warden"
# The settings' own client.
CLIENT = Client(name="client-a", identification="a passkey")
PORTFOLIO = Portfolio(CLIENT, [Member(name="member-1", client=CLIENT)])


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


class MadeUpStop:
    def __init__(self):
        self.switch = Switch.CLEAR

    def ask(self, stage):
        return self.switch


@pytest.fixture
def parts():
    """The parts of the instance the command uses, which a test can change."""
    return SimpleNamespace(
        record=InMemoryRecord(),
        members=lambda: PORTFOLIO,
        stop=MadeUpStop(),
        rotation_turn=nullcontext,
    )


@pytest.fixture
def report(settings_file, parts, capsys):
    """Runs the command for `secret`; gives its exit code and its last log line, as text and as
    read."""

    def run(secret, *more, by=WARDEN, at=NOW, settings=settings_file):
        argv = ["--settings", str(settings), "--secret", secret, "--by", by, *more]
        code = main(argv, parts_of=lambda settings: parts, now=lambda: at)
        said = capsys.readouterr().out
        return SimpleNamespace(code=code, said=said, line=json.loads(said.splitlines()[-1]))

    return run
