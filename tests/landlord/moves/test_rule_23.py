"""Rule 23: no log line or reason gives anything of what a move's record holds under `before`, or a
key or a value that isn't of its shape."""

import pytest

from tests.landlord.moves.conftest import APP, app_container, move_record

MARKER = "zz-made-up-setting-value"


@pytest.mark.parametrize(
    "changed", [{"before": {"made": MARKER}}, {"state": MARKER}, {MARKER: 1}, {"before": MARKER}]
)
def test_rule_23_nothing_of_before_or_of_what_is_damaged_is_said(world, capfd, changed):
    world.runs(app_container())
    world.docker.failing.add("disconnect")
    world.place(move_record("moved") | changed, f"client-a.{APP}")
    reason = world.hold().reason
    assert APP in reason
    assert MARKER not in reason + capfd.readouterr().out
