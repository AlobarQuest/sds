"""`sds-rotate-secret`, run as the command on a made-up instance settings file, over a rotation
flow's record in memory, which a test steps as the instance would, and a stop the test sets. Every
name and value here is made up; the secrets are the inventory's names."""

import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from sds.instance.rotate_secret import main
from sds.instance.rotation_shown import shown_from
from sds.intake.wardens_ask import name_of
from tests.identity_and_secrets.rotation.conftest import SECRET, world_of
from tests.instance.report_exposure.conftest import CLIENT, MadeUpStop, settings_file
from tests.instance.report_exposure.conftest import structlog_as_it_was as structlog_as_it_was
from tests.instance.start.conftest import values
from tests.members_and_directives.rotation.conftest import NOW, RotationFlow
from tests.members_and_directives.rotation.conftest import retried as retried

__all__ = ["settings_file", "values"]

WARDEN = "a made-up Warden"
ASK = name_of(NOW)


@pytest.fixture
def flow():
    """The instance's rotations, which the settings' own client's are."""
    return RotationFlow(world_of(CLIENT))


@pytest.fixture
def parts(flow):
    """The parts of the instance the command uses, which a test can change."""
    return SimpleNamespace(record=flow.record, stop=MadeUpStop(), rotation_turn=nullcontext)


@pytest.fixture
def command(settings_file, parts, capsys):
    """Runs the command; gives its exit code, all it said, its last line, and what that shows."""

    def run(what, *given, settings=settings_file, at=NOW):
        argv = [what, "--settings", str(settings), *given]
        code = main(argv, parts_of=lambda settings: parts, now=lambda: at)
        said, errors = capsys.readouterr()
        last = said.splitlines()[-1]
        assert errors == ""
        return SimpleNamespace(code=code, said=said, line=json.loads(last), shown=shown_from(last))

    return run


@pytest.fixture
def ask(command):
    def run(secret=SECRET, ask=ASK, by=WARDEN, client=CLIENT.name, **given):
        whose = ("--client", client)
        return command("ask", *whose, "--secret", secret, "--ask", ask, "--by", by, **given)

    return run


@pytest.fixture
def show(command):
    def run(work, client=CLIENT.name, **given):
        return command("show", "--client", client, "--work", work, **given)

    return run
