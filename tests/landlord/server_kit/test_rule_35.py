"""Rule 35, the kit's part: a new instance holds until a person clears the Warden's stop, and the
kit never clears it nor sets it again."""

STOP = "/run/sds/wardens-stop"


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
