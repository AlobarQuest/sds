"""An application that was deleted in the hosting, and a domain that was added there, since a move
to the landlord's build: no deploy waits for good, and no domain is dropped."""

import pytest

from sds.checks.result import Answer
from tests.landlord.conftest import OTHER_COMMIT
from tests.landlord.move_build.conftest import NAME, OLD, SITES, Killed

ADDED = "more.web-a.example.test"


def _deleted(moving, uuid):
    del moving.coolify.apps[uuid]
    for container, each in list(moving.docker.hosted.items()):
        if uuid in each.labels.values():
            del moving.docker.hosted[container]


def _deploys(moving):
    asked = {"resource": NAME, "commit": OTHER_COMMIT}
    return moving.running.ask("/v1/deploy", asked)[0]


def _gets_a_domain(moving, uuid):
    moving.coolify.apps[uuid]["fqdn"] += f",https://{ADDED}"
    moving.coolify._queues(uuid)
    moving.waits(1)
    moving.waits(1)


def test_a_way_back_to_an_application_that_was_deleted_is_refused_and_changes_nothing(moving):
    moving.moved()
    _deleted(moving, OLD)
    before = moving.everything()
    result = moving.put_back()
    assert result.answer is Answer.FAILED
    assert result.reason.startswith("refused, and nothing is changed")
    assert OLD in result.reason
    assert (moving.everything(), moving.hand.did) == (before, [])
    assert _deploys(moving) == 202


def test_a_way_back_whose_old_application_cant_be_read_is_couldnt_check(moving):
    moving.moved()
    moving.coolify.failing.add(("GET", OLD))
    before = moving.everything()
    assert moving.put_back().answer is Answer.COULDNT_CHECK
    assert moving.everything() == before


def test_a_way_back_whose_old_application_went_meanwhile_is_ended_by_a_move(moving):
    moving.moved()
    moving.coolify.failing.add(("POST", "deploy"))
    assert moving.put_back().answer is Answer.COULDNT_CHECK
    moving.coolify.failing.clear()
    _deleted(moving, OLD)
    assert moving.move().answer is Answer.PASSED
    assert moving.record()["state"] == "moved"
    assert moving.serving() == [moving.new]
    assert _deploys(moving) == 202


def test_a_move_whose_new_application_went_meanwhile_is_taken_back(moving):
    moving.coolify.failing.add(("POST", "stop"))
    moving.broken.add("newapp1")
    assert moving.move().answer is Answer.COULDNT_CHECK
    moving.coolify.failing.clear()
    _deleted(moving, "newapp1")
    assert moving.put_back().answer is Answer.PASSED
    assert moving.serving() == [OLD]
    assert _deploys(moving) == 202


def test_a_domain_added_since_the_move_is_served_after_the_way_back(moving):
    moving.moved()
    new = moving.new
    _gets_a_domain(moving, new)
    assert moving.serving(ADDED) == [new]
    assert moving.put_back().answer is Answer.PASSED
    for each in (*SITES, ADDED):
        assert moving.serving(each) == [OLD]
    assert f"https://{ADDED}" in moving.coolify.apps[OLD]["fqdn"]
    assert moving.coolify.apps[new]["fqdn"] is None
    assert moving.gaps == []


def test_a_domain_added_while_the_way_back_is_half_done_is_served_after_it(moving):
    moving.moved()
    moving.broken.add(OLD)
    assert moving.put_back().answer is Answer.COULDNT_CHECK
    moving.broken.clear()
    _gets_a_domain(moving, moving.new)
    assert moving.put_back().answer is Answer.PASSED
    assert moving.serving(ADDED) == [OLD]
    assert moving.gaps == []


def test_a_domain_added_while_a_move_is_half_done_holds_it_until_its_taken_back(moving):
    moving.broken.add("newapp1")
    assert moving.move().answer is Answer.COULDNT_CHECK
    moving.broken.clear()
    _gets_a_domain(moving, OLD)
    result = moving.move()
    assert result.answer is Answer.FAILED
    assert "domains" in result.reason
    assert moving.serving(ADDED) == [OLD]
    assert moving.put_back().answer is Answer.PASSED
    assert moving.serving(ADDED) == [OLD]
    assert moving.gaps == []


@pytest.mark.parametrize("fqdn", [None, ""])
def test_a_way_back_of_an_app_with_no_domain_is_refused(moving, fqdn):
    moving.moved()
    moving.coolify.apps[moving.new]["fqdn"] = fqdn
    before = moving.everything()
    assert moving.put_back().answer is not Answer.PASSED
    assert moving.everything() == before


def test_a_stop_that_ended_is_waited_for_once(moving, monkeypatch):
    journal = moving.running.launches.journal
    written = journal.write_build_move

    def killed(client, app, record):
        if moving.hand.did and moving.hand.did[-1] == ("stop", OLD):
            monkeypatch.undo()
            raise Killed
        written(client, app, record)

    monkeypatch.setattr(journal, "write_build_move", killed)
    with pytest.raises(Killed):
        moving.move()
    assert moving.record()["stopping"] == OLD
    began = moving.running.launches.now()
    assert moving.put_back().answer is Answer.PASSED
    assert (moving.running.launches.now() - began).total_seconds() < 60
    assert moving.gaps == []
