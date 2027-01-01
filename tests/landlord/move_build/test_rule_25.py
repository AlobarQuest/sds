"""Rule 25: a move to the landlord's build and its way back each say what they'll change before they
change anything, and then change that alone."""

import json

from sds.checks.result import Answer
from tests.landlord.conftest import COMMIT
from tests.landlord.move_build.conftest import DATABASES, OLD, OTHERS, SITES, STORE

ADDRESSES = [f"https://{each}" for each in SITES]


def _said_before_the_first_change(moving, monkeypatch, capfd, act):
    """The log lines that `act` had written as it made its first change."""
    journal, lines = moving.running.launches.journal, []
    writes = journal.write_build_move

    def first(*given):
        if not lines:
            lines.extend(json.loads(each) for each in capfd.readouterr().out.splitlines())
        return writes(*given)

    monkeypatch.setattr(journal, "write_build_move", first)
    before = len(moving.hand.did)
    assert act().answer is Answer.PASSED
    assert moving.hand.did[before][0] == "write"
    return lines[-1]


def test_rule_25_a_move_says_what_it_will_change_first(moving, monkeypatch, capfd):
    line = _said_before_the_first_change(moving, monkeypatch, capfd, moving.move)
    assert line["event"] == "what the move to the landlord's build will do"
    assert (line["client"], line["commit"], line["domains"]) == ("client-a", COMMIT, ADDRESSES)
    assert line["makes"] == moving.coolify.apps[moving.new]["name"]
    assert line["stops_and_keeps"] == line["records_in_place_of"] == OLD


def test_rule_25_a_way_back_says_what_it_will_change_first(moving, monkeypatch, capfd):
    moving.moved()
    line = _said_before_the_first_change(moving, monkeypatch, capfd, moving.put_back)
    assert line["event"] == "what the way back from the landlord's build will do"
    assert (line["starts"], line["stops_and_keeps"]) == (OLD, moving.new)
    assert (line["commit"], line["domains"]) == (COMMIT, ADDRESSES)


def test_rule_25_nothing_but_the_apps_own_two_applications_is_changed(moving):
    store = moving.docker.hosted[STORE]
    assert moving.move().answer is Answer.PASSED
    assert moving.put_back().answer is Answer.PASSED
    named = {each[1] for each in moving.hand.did if each[0] not in ("write", "source", "no source")}
    assert named == {OLD, moving.new}
    assert not [each for each in moving.hand.did if {OTHERS, DATABASES} & set(each)]
    assert moving.docker.hosted[STORE] == store
    assert set(moving.coolify.apps) == {OLD, OTHERS, moving.new}
