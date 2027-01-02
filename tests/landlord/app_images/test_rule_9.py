"""Rule 9, for an app the landlord builds: a version that isn't healthy never answers started. The
create has Coolify keep the one before until the new one is healthy (`test_coolify_creates`)."""

import pytest

from tests.landlord.conftest import COMMIT, OTHER_COMMIT, log_lines


def becomes(built, *healths):
    """Has each start put up a container whose health is each of `healths` in turn, a look apart,
    and then stays at the last."""
    left = list(healths)

    def health():
        return left.pop(0) if len(left) > 1 else left[0]

    built.hosting.starts = lambda app, image: built.runs(image, health=health)


@pytest.mark.parametrize("health", ["unhealthy", "starting"])
def test_rule_9_a_version_that_isnt_healthy_in_time_isnt_started(built, health, capfd):
    becomes(built, health)
    assert built.deploy() == 503
    assert "isn't healthy" in log_lines(capfd.readouterr())[-1]["reason"]


def test_rule_9_a_version_is_started_once_its_healthy(built):
    becomes(built, "starting", "starting", "healthy")
    assert built.deploy() == 202
    assert built.ticks.at > 0


@pytest.mark.parametrize("says", ["", "none"])
def test_rule_9_a_version_docker_gives_no_health_for_is_never_started(built, says, capfd):
    """As one that was started with the check off, before it was turned on."""
    becomes(built, says)
    assert built.deploy() == 503
    assert "restart the app" in log_lines(capfd.readouterr())[-1]["reason"]


@pytest.mark.parametrize("is_off", [True, False])
def test_rule_9_with_coolifys_check_off_or_unread_nothing_is_changed(built, is_off, capfd):
    if is_off:
        built.hosting.health_check = None
    else:
        built.hosting.unread = "health_check_enabled"
    assert built.deploy() == 503
    assert built.docker.builds == [] and built.hosting.changes == []
    assert "health_check_enabled" in log_lines(capfd.readouterr())[-1]["reason"]


def test_rule_9_asked_again_an_unhealthy_version_isnt_started_or_restarted(built):
    becomes(built, "unhealthy")
    assert (built.deploy(), built.deploy()) == (503, 503)
    assert built.built == [COMMIT]
    assert [change[0] for change in built.hosting.changes] == ["name", "start"]


def test_rule_9_a_version_coolify_wont_roll_out_leaves_the_one_before(built):
    """Coolify stops a new container that isn't healthy, and the one before goes on."""
    assert built.deploy(COMMIT) == 202
    before = dict(built.docker.hosted)
    built.hosting.starts = lambda app, image: None
    assert built.deploy(OTHER_COMMIT) == 503
    assert built.docker.hosted == before


def test_rule_9_a_check_turned_off_during_the_build_starts_nothing(built):
    build_image = built.docker.build_image

    def turned_off_meanwhile(*given, **limits):
        build_image(*given, **limits)
        built.hosting.health_check = None

    built.docker.build_image = turned_off_meanwhile
    assert built.deploy() == 503
    assert built.hosting.changes == []
