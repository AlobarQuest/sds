"""What a move to the landlord's build, and its way back, do when something fails on the way: one of
the two applications serves all the while, and running it again goes on."""

import pytest

from sds.checks.result import Answer
from sds.landlord.vendors import BuildFailed
from tests.landlord.conftest import COMMIT, OTHER_COMMIT
from tests.landlord.move_build.conftest import NAME, OLD, OTHERS, SITES, variable


def _ends(moving, answer, saying, act=None):
    result = (act or moving.move)()
    assert result.answer is answer, result
    assert saying in result.reason
    assert moving.gaps == []
    return result


def test_a_new_application_that_isnt_healthy_never_gets_the_domains(moving):
    moving.coolify.unhealthy.add("newapp1")
    _ends(moving, Answer.COULDNT_CHECK, "no running container")
    assert moving.serving() == [OLD]
    assert moving.coolify.apps["newapp1"]["fqdn"] is None
    assert moving.created()["uuid"] == OLD
    moving.coolify.unhealthy.clear()
    assert moving.move().answer is Answer.PASSED


def test_a_build_that_fails_leaves_the_old_application_serving(moving):
    moving.docker.build_raises = BuildFailed("made up")
    _ends(moving, Answer.FAILED, "the landlord's build of the app failed")
    assert moving.serving() == [OLD]
    moving.docker.build_raises = None
    assert moving.move().answer is Answer.PASSED


def test_a_domain_that_another_application_holds_is_never_forced(moving):
    def taken():
        moving.coolify.apps[OTHERS]["fqdn"] = f"https://{SITES[0]}"

    moving.then = [taken]
    _ends(moving, Answer.COULDNT_CHECK, "domain")
    assert moving.coolify.apps["newapp1"]["fqdn"] is None
    assert moving.serving() == [OLD]


def test_domains_that_the_hosting_didnt_keep_stop_the_move(moving):
    moving.coolify.ignores_domains = True
    _ends(moving, Answer.COULDNT_CHECK, "domain")
    assert moving.serving() == [OLD]
    assert moving.created()["uuid"] == OLD


def test_an_app_that_doesnt_answer_beside_its_new_application_keeps_both(moving):
    moving.broken.add("newapp1")
    _ends(moving, Answer.COULDNT_CHECK, "answer")
    assert set(moving.serving()) == {OLD, "newapp1"}
    assert moving.created()["uuid"] == OLD


def test_the_old_application_is_started_again_when_the_new_one_doesnt_answer_alone(moving):
    sees = moving.coolify.goes_on

    def breaks():
        stops = bool(moving.coolify.stopping)
        sees()
        if stops:
            moving.broken.add("newapp1")

    moving.coolify.goes_on = breaks
    result = moving.move()
    assert result.answer is Answer.FAILED
    assert "started again" in result.reason
    assert moving.runs_of(OLD) == [COMMIT]
    assert set(moving.serving()) == {OLD, "newapp1"}
    assert set(moving.coolify.apps[OLD]["fqdn"].split(",")) == {f"https://{e}" for e in SITES}


def test_a_new_application_that_doesnt_answer_is_taken_back_by_saying_so(moving):
    moving.moved()
    moving.broken.add("newapp1")
    _ends(moving, Answer.COULDNT_CHECK, "answer", moving.put_back)
    assert moving.put_back(not_answering=True).answer is Answer.PASSED
    assert moving.serving() == [OLD]
    assert moving.gaps == []


def test_a_variable_taken_off_the_old_application_meanwhile_holds_the_move(moving):
    def taken_off():
        moving.coolify.variables[OLD] = moving.coolify.variables[OLD][1:]

    moving.coolify.failing.add(("POST", "deploy"))
    assert moving.move().answer is Answer.COULDNT_CHECK
    moving.coolify.failing.clear()
    taken_off()
    _ends(moving, Answer.FAILED, "variables that the old one doesn't: DATABASE_URL")
    assert moving.serving() == [OLD]


def test_a_variable_set_by_hand_meanwhile_comes_over_too(moving):
    moving.coolify.failing.add(("POST", "deploy"))
    assert moving.move().answer is Answer.COULDNT_CHECK
    moving.coolify.failing.clear()
    moving.coolify.variables[OLD].append(variable("LATER", "made-up"))
    assert moving.move().answer is Answer.PASSED
    assert moving.values("newapp1")["LATER"] == "made-up"


def test_an_app_deployed_by_hand_meanwhile_holds_the_move(moving):
    moving.coolify.failing.add(("POST", "deploy"))
    assert moving.move().answer is Answer.COULDNT_CHECK
    moving.coolify.failing.clear()
    moving.old_runs_as(image=f"{OLD}:{OTHER_COMMIT}")
    _ends(moving, Answer.FAILED, "another commit")
    assert moving.put_back().answer is Answer.PASSED
    assert moving.runs_of(OLD) == [OTHER_COMMIT]


def test_a_move_isnt_started_while_its_way_back_is_under_way(moving):
    moving.moved()
    moving.coolify.failing.add(("POST", "stop"))
    assert moving.put_back().answer is Answer.COULDNT_CHECK
    moving.coolify.failing.clear()
    moving.hand.did.clear()
    _ends(moving, Answer.FAILED, "its way back is under way")
    assert moving.hand.did == []


@pytest.mark.parametrize(
    "what",
    [
        ("POST", "dockerimage"),
        ("PATCH", "bulk"),
        ("PATCH", "newapp1"),
        ("POST", "deploy"),
        ("POST", "stop"),
        ("PATCH", OLD),
    ],
)
def test_a_hosting_that_fails_at_any_step_leaves_the_app_served_and_the_move_goes_on(moving, what):
    moving.coolify.failing.add(what)
    assert moving.move().answer is Answer.COULDNT_CHECK
    assert moving.serving()
    moving.coolify.failing.clear()
    assert moving.move().answer is Answer.PASSED
    assert moving.gaps == []
    assert moving.created(name=NAME)["uuid"] == moving.new
