"""Rule 15: one repeatable process creates an instance. Run again, the kit changes nothing; stopped
partway, by a failure or for a person, it goes on from there."""

import pytest
from kit import A_PERSONS_STEP, STEPS

from tests.landlord.server_kit.conftest import PROXY, world_for

NAMES = [name for name, _ in STEPS]
APPS, INSTANCE, LANDLORD = (f"sds-testclient-{each}" for each in ("apps", "instance", "landlord"))


def test_rule_15_one_run_creates_every_part_and_a_second_changes_nothing(world):
    code, lines, changes = world.run()
    assert (code, [line["step"] for line in lines[:-1]]) == (0, NAMES)
    assert {line["answer"] for line in lines} == {"passed"}
    assert changes
    boxes = world.server.boxes
    assert len(boxes) == 5
    [landlord] = world.server.named("landlord-")
    assert boxes["testclient-instance"].networks == {INSTANCE, LANDLORD}
    assert LANDLORD in boxes[landlord].networks
    assert boxes[PROXY].networks == {"coolify", APPS, INSTANCE}

    code, lines, changes = world.run()
    assert (code, changes) == (0, [])
    assert (lines[-1]["run"], lines[-1]["answer"], lines[-1]["changed"]) == ("done", "passed", [])


def test_rule_15_a_persons_step_is_named_and_the_next_run_goes_on_from_it(tmp_path, capsys):
    world = world_for(tmp_path, capsys)
    code, lines, _ = world.run()
    assert code == A_PERSONS_STEP
    assert lines[-2]["step"] == lines[-1]["at"] == "place in Coolify"
    assert lines[-2]["answer"] == "couldn't check"
    assert APPS in lines[-2]["reason"] and INSTANCE in lines[-2]["reason"]
    assert "add a destination" in lines[-2]["person"]
    assert world.server.named("landlord-") == []

    world.coolify.person_adds_destinations()
    code, lines, _ = world.run()
    assert code == 0
    before = [line for line in lines if line.get("step") in NAMES[: NAMES.index("landlord")]]
    assert [line["changed"] for line in before] == [False] * len(before)


@pytest.mark.parametrize(
    ("failing", "at"),
    [("firewall", "firewall"), ("migrate", "record's migrations"), ("ask", "Change Manager")],
)
def test_rule_15_a_run_stopped_by_a_failure_goes_on_from_there(world, failing, at):
    world.server.failing.add(failing)
    code, lines, _ = world.run()
    assert code in (1, 3)
    assert lines[-1]["at"] == at
    world.server.failing.clear()
    code, lines, changes = world.run()
    assert code == 0
    made_before = [line for line in lines if line.get("step") in NAMES[: NAMES.index(at)]]
    assert not any(line["changed"] for line in made_before)
    assert changes
    assert world.run()[2] == []


def test_rule_15_a_new_container_of_the_instance_is_joined_and_given_its_files_again(world):
    world.run()
    boxes = world.server.boxes
    first = boxes["testclient-instance"]
    first.files["/run/sds/wardens-stop"] = (b"clear\n", 0o400, (0, 0))
    app = next(u for u, e in world.coolify.resources.items() if e["name"] == "testclient-instance")
    world.coolify._deploy(app)
    assert boxes["testclient-instance"].networks == {INSTANCE}
    assert boxes["testclient-instance"].files == {}
    assert world.run()[0] == 0
    again = boxes["testclient-instance"]
    assert again.networks == {INSTANCE, LANDLORD}
    assert set(again.files) == set(first.files)
    # A new container holds until a person clears it (rule 35), and its credential is a new one.
    assert again.files["/run/sds/wardens-stop"][0] == b"stop\n"
    credential = "/run/sds/landlord-credential"
    assert again.files[credential] != first.files[credential]
    assert world.run()[2] == []
