"""Rule 35, the kit's part: a new instance holds until a person clears the Warden's stop, and the
kit never clears it nor sets it again. A finished run whose instance still holds says so, and how a
person clears it."""

from pathlib import Path

import pytest

from tests.landlord.server_kit.conftest import KIT

STOP = "/run/sds/wardens-stop"
HEARTBEAT = "/run/sds/heartbeat-address"
RUNBOOK = Path(KIT).parents[1] / "docs" / "operations" / "server-run.md"


def test_rule_35_the_stop_is_placed_before_the_token_the_instance_starts_on(world):
    _, _, changes = world.run()
    assert world.server.boxes["testclient-instance"].files[STOP][0] == b"stop\n"
    stop = changes.index(f"write testclient-instance {STOP}")
    assert stop < changes.index("write testclient-instance /run/sds/bitwarden-token")


def test_rule_35_a_stop_a_person_cleared_is_left_as_they_left_it(world):
    world.run()
    world.server.boxes["testclient-instance"].files[STOP] = (b"clear\n", 0o400, (0, 0))
    assert world.run()[2] == []
    assert world.server.boxes["testclient-instance"].files[STOP][0] == b"clear\n"


def test_rule_35_a_finished_run_says_the_stop_still_holds_and_how_a_person_clears_it(world):
    for _ in range(2):
        code, lines, _ = world.run()
        assert (code, lines[-1]["run"]) == (0, "done")
        said, _, command = lines[-1]["person"].partition(" clears it: ")
        assert "the Warden's stop is set" in said and "a person" in said
        assert command.replace("testclient", "<client>") in RUNBOOK.read_text()


@pytest.mark.parametrize("text", [b"clear", b"clear\n"])
def test_rule_35_a_cleared_stop_leaves_a_person_nothing_to_do(world, text):
    world.run()
    files = world.server.boxes["testclient-instance"].files
    files[STOP] = (text, 0o400, (0, 0))
    files[HEARTBEAT] = (b"a made-up address", 0o400, (1, 1))
    assert "person" not in world.run()[1][-1]


def test_rule_35_a_stop_of_any_other_text_still_holds(world):
    world.run()
    world.server.boxes["testclient-instance"].files[STOP] = (b"cleared", 0o400, (0, 0))
    assert "the Warden's stop is set" in world.run()[1][-1]["person"]
