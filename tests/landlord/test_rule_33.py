"""Rule 33, the launches' part: a launch starts only from an image on the landlord's own list, each
pinned by its digest, whatever the ask says."""

from dataclasses import replace

from tests.landlord.conftest import (
    COMMIT,
    PINNED_IMAGE,
    PROBE_IMAGE,
    log_lines,
    start_body,
    started,
)

START = "/v1/launch/start"


def test_rule_33_a_launch_from_a_pinned_image_the_list_lacks_is_refused_and_makes_nothing(
    landlord, docker, capfd
):
    for image in (PROBE_IMAGE, PINNED_IMAGE.replace("ab", "ba"), "other/" + PINNED_IMAGE):
        assert landlord.ask(START, start_body(image=image))[0] == 403
    assert (docker.pulled, docker.created, landlord.launches.code.asked) == ([], [], [])
    assert "image" in log_lines(capfd.readouterr())[-1]["reason"]


def test_rule_33_a_launch_from_an_image_on_the_list_starts_from_it(landlord, docker):
    launch = started(landlord)
    assert dict(docker.created)[launch].image == PINNED_IMAGE
    assert landlord.launches.code.asked == [("made-up-owner/a-web", COMMIT)]


def test_rule_33_a_launch_that_stands_is_answered_after_its_image_leaves_the_list(landlord, docker):
    first = landlord.ask(START, start_body())
    assert first[0] == 200
    made = list(docker.created)
    changed = replace(landlord.launches.settings, launch_images=(PROBE_IMAGE,))
    landlord.launches.settings = changed

    assert landlord.ask(START, start_body()) == first
    assert landlord.ask(START, start_body(number=2))[0] == 403
    assert docker.created == made
