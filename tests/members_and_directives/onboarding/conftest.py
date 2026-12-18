"""The hand-add command, run on a made-up instance settings file and footprint file, adding to a
member record in memory. Every name and value here is made up."""

import tomllib
from datetime import UTC, datetime

import pytest

from sds.instance.outside_settings import CLIENT_NAME
from sds.members_and_directives.onboard_by_hand import main
from sds.members_and_directives.onboarding_file import onboarding_from
from sds.record.samples import WARDEN, approval_of
from tests.instance.start.conftest import values
from tests.record.conftest import InMemoryMemberRecord

__all__ = ["values"]

NOW = datetime(2026, 12, 16, 9, tzinfo=UTC)
PERSON = "Made-up Warden"
FOOTPRINT = """\
member = "app-a"
owner = "example-owner"
repository = "example-app"
resource = "repository-resource-1"
npm = true
commands = ["test", "build"]

[deploys]
app = "app-resource-1"
running_commit_host = "app.example.test"
running_commit_path = "/commit"
health_host = "app.example.test"
health_path = "/health"
"""


@pytest.fixture
def approval(values):
    """The onboarding of `FOOTPRINT` proposed, and the client's approval of it."""
    client = tomllib.loads(f"name = {values[CLIENT_NAME.name]}")["name"]
    return list(approval_of(onboarding_from(FOOTPRINT, client, WARDEN, NOW)))


@pytest.fixture
def record(approval):
    """A member record that holds `approval`, and nothing more."""
    record = InMemoryMemberRecord()
    for entry in approval:
        record.add(entry)
    return record


@pytest.fixture
def settings_file(tmp_path, values):
    path = tmp_path / "settings.toml"
    path.write_text("".join(f"{name} = {value}\n" for name, value in values.items()))
    return path


@pytest.fixture
def run(tmp_path, settings_file, record):
    """Runs the command on `footprint`'s text, as `by`, adding to `record`; gives its exit code."""

    def run_with(footprint=FOOTPRINT, by=PERSON, adds_to=record):
        path = tmp_path / "footprint.toml"
        path.write_text(footprint)
        argv = ["--settings", str(settings_file), "--footprint", str(path), "--by", by]
        return main(argv, member_record_of=lambda settings: adds_to, now=lambda: NOW)

    return run_with
