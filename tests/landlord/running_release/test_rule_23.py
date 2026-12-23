"""Rule 23: the check's heartbeat address, and what else the containers and the replies hold, never
appear in a log line, a body, or the note, however a pass ends."""

import pytest

from sds.checks.release_list import LANDLORD
from sds.identity_and_secrets.outbound import Reply
from tests.landlord.running_release.conftest import LANDLORDS


@pytest.mark.parametrize("outcome", ["taken", "fails", "redirected", "echoed"])
@pytest.mark.parametrize("behind", [False, True])
def test_rule_23_the_address_is_never_said(world, capfd, outcome, behind):
    secret = world.address.rsplit("/", 1)[1]
    answer = {
        "taken": Reply(200, b"OK"),
        "fails": ValueError(world.address),
        "redirected": Reply(302, b"", world.address),
        "echoed": Reply(404, world.address.encode()),
    }[outcome]
    if behind:
        world.runs(LANDLORDS, 7, LANDLORD)
        world.beat()
    for signal in ("", "/fail"):
        world.outside.answers[f"{world.address}{signal}"] = answer
    signal, body = world.beat(24 * 7)
    assert signal == ("fail" if behind else "") and body
    captured = capfd.readouterr()
    everything = captured.out + captured.err + body + world.note.read_text() + repr(world.check)
    assert secret not in everything and "healthchecks.example.test" not in everything


def test_rule_23_an_image_named_with_what_looks_like_a_secret_is_never_repeated(world, capfd):
    world.docker.others[LANDLORDS].image = "made-up-user:made-up-marker@registry.example.test/x:1"
    assert world.beat() is None
    assert "made-up-marker" not in capfd.readouterr().out + world.note.read_text()


def test_rule_23_with_no_address_placed_the_check_goes_on_and_the_log_says_so(world, capfd):
    (world.folder / "release-address").unlink()
    world.runs(LANDLORDS, 7, LANDLORD)
    world.beat()
    capfd.readouterr()
    assert world.beat(25) is None
    assert "the landlord has run" in capfd.readouterr().out
