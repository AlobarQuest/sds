"""`sds-show-onboarding` as it's run: its last line is the contract's, it changes nothing, and what
it can't start on has its own exit code."""

import json

import pytest
import structlog

from sds.instance.onboarding_steps import Part, shown_from
from sds.instance.show_onboarding import main
from tests.instance.show_onboarding.conftest import onboard
from tests.instance.start.conftest import values

__all__ = ["values"]


@pytest.fixture(autouse=True)
def structlog_as_it_was():
    """`main` configures structlog for the process; each test leaves it as it found it."""
    yield
    structlog.reset_defaults()


@pytest.fixture
def show(tmp_path, values, member, capsys):
    path = tmp_path / "settings.toml"

    def run(parts_of=lambda settings: member, **changed):
        given = values | changed
        path.write_text("".join(f"{name} = {value}\n" for name, value in given.items()))
        code = main(["--settings", str(path), "--member", member.name.name], parts_of=parts_of)
        return code, capsys.readouterr().out.splitlines()

    return run


def test_its_last_line_is_the_contracts_and_nothing_is_added(show, member):
    onboard(member).is_backed_up()
    before = list(member.member_record.kept), list(member.record.kept)
    code, lines = show()
    assert (code, shown_from(lines[-1], "client-a", member.name.name)) == (0, member.shown())
    assert (member.member_record.kept, member.record.kept) == before


def test_the_settings_turn_the_backups_off(show, member):
    onboard(member)
    _, lines = show(backups_off_for=json.dumps([member.name.name]))
    assert json.loads(lines[-1])["parts"][Part.BACKUP.value]["stands"] == "nothing needed"


def test_refused_settings_and_parts_that_cant_be_built_show_nothing(show):
    code, lines = show(record_port='"zz"')
    assert (code, "parts" in json.loads(lines[-1])) == (2, False)

    def raises(settings):
        raise ConnectionError("zz-made-up-address")

    code, lines = show(raises)
    assert (code, json.loads(lines[-1])["reason"]) == (3, "ConnectionError")
    assert "zz-made-up" not in "".join(lines)
