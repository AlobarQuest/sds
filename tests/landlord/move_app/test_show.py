"""A move's record, as the landlord prints it for `sds-onboard`: whatever state it's in, and never
as moved when there's none or it can't be read. Printing it changes nothing."""

import json

import pytest

from sds.checks.result import Answer
from sds.landlord.take_over_run import alone
from tests.landlord.move_app.conftest import APPS_NAME, DATABASES_NAME
from tests.landlord.take_over.conftest import APP, DATABASE


def test_a_moved_app_is_printed_with_what_was_approved_and_when(moving, capsys):
    moving.moved()
    capsys.readouterr()
    before = moving.everything()
    result = moving.show()
    assert result.answer is Answer.PASSED, result.reason
    [line] = capsys.readouterr().out.splitlines()
    assert json.loads(line) == {
        "client": "client-a",
        "state": "moved",
        "list_fingerprint": moving.approved["list_fingerprint"],
        "proposal_fingerprint": moving.approved["proposal_fingerprint"],
        "app": {"name": APPS_NAME, "uuid": APP},
        "databases": [{"name": DATABASES_NAME, "uuid": DATABASE}],
        "printed_at": moving.running.launches.now().isoformat(),
    }
    assert (moving.everything(), moving.hand.did) == (before, [])


@pytest.mark.parametrize("state", ["moving", "putting_back", "put_back"])
def test_any_other_state_is_printed_as_it_is(moving, capsys, state):
    if state == "moving":
        moving.coolify.healthy = False
        moving.move()
    else:
        moving.moved()
        moving.coolify.healthy = state == "put_back"
        moving.put_back()
    capsys.readouterr()
    assert moving.show().answer is Answer.PASSED
    assert json.loads(capsys.readouterr().out)["state"] == state


@pytest.mark.parametrize("given", [{}, {"client": "client-b"}, {"app": "otherappuuid"}])
def test_a_move_that_isnt_recorded_is_said_and_nothing_is_printed(moving, capsys, given):
    if given:
        moving.moved()
        capsys.readouterr()
    result = moving.show(**given)
    assert result.answer is Answer.FAILED
    assert "no move of the app is recorded" in result.reason
    assert capsys.readouterr().out == ""


def test_a_damaged_record_is_couldnt_check_and_nothing_is_printed(moving, capsys):
    moving.moved()
    capsys.readouterr()
    (moving.state / "moves" / f"client-a.{APP}.json").write_text("not JSON")
    result = moving.show()
    assert result.answer is Answer.COULDNT_CHECK
    assert "damaged" in result.reason
    assert capsys.readouterr().out == ""


def test_its_printed_while_another_of_the_takeovers_commands_runs(moving):
    moving.moved()
    with alone(moving.state):
        assert moving.show().answer is Answer.PASSED
