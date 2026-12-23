"""Rule 35, the kit's part: a new client's instance holds until a person clears the Warden's stop,
and the kit never clears it. A finished run whose instance still holds says so, and how a person
clears it. `put_back/test_rule_35.py` holds the switch itself."""

from pathlib import Path

from tests.landlord.server_kit.conftest import KIT

STOP = "/run/sds/wardens-stop"
RUNBOOK = Path(KIT).parents[1] / "docs" / "operations" / "server-run.md"


def test_rule_35_the_stop_is_placed_before_the_token_the_instance_starts_on(world):
    _, _, changes = world.run()
    assert world.server.boxes["testclient-instance"].files[STOP][0] == b"stop\n"
    stop = changes.index(f"write testclient-instance {STOP}")
    assert stop < changes.index("write testclient-instance /run/sds/bitwarden-token")


def test_rule_35_a_stop_a_person_cleared_is_left_as_they_left_it(world):
    world.run()
    assert world.person_says("clear") == 0
    assert world.run()[2] == []
    assert world.server.boxes["testclient-instance"].files[STOP][0] == b"clear\n"


def test_rule_35_a_finished_run_says_the_stop_still_holds_and_how_a_person_clears_it(world):
    for _ in range(2):
        code, lines, _ = world.run()
        assert (code, lines[-1]["run"]) == (0, "done")
        said, _, command = lines[-1]["person"].partition(" clears it: ")
        assert "the Warden's stop is set" in said and "a person" in said
        assert command.replace("testclient", "<client>") in RUNBOOK.read_text()


def test_rule_35_a_cleared_stop_leaves_a_person_nothing_to_do(whole):
    assert "person" not in whole.run()[1][-1]


def test_rule_35_a_stop_of_any_other_text_still_holds(world):
    world.run()
    world.server.boxes["testclient-instance"].files[STOP] = (b"cleared", 0o400, (0, 0))
    assert "the Warden's stop is set" in world.run()[1][-1]["person"]
