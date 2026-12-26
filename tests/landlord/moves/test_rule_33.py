"""Rule 33: what has the proxy read Docker again runs the probe's image, pinned by its digest."""

from tests.landlord.conftest import PROBE_IMAGE
from tests.landlord.moves.conftest import move_record


def test_rule_33_the_container_that_wakes_the_proxy_runs_the_pinned_probe_image(world):
    world.place(move_record("moved"))
    world.hold()
    [(_, new)] = world.docker.created
    # It exits at once, and reaches nothing.
    assert (new.image, new.network) == (PROBE_IMAGE, "none")
    assert new.command == ("python3", "-c", "pass")
