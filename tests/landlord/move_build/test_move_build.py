"""The whole move of an app to the landlord's build, and its whole way back, beside another client's
app that neither ever changes."""

import json

from sds.checks.result import Answer
from sds.landlord.app_sources import built_by_coolify, own_app
from sds.landlord.coolify_copies import RUN_OPTIONS
from tests.landlord.conftest import COMMIT, OTHER_COMMIT
from tests.landlord.move_build.conftest import (
    ENTRY,
    NAME,
    OLD,
    SITES,
    STORE,
    VARIABLES,
    variable,
)


def test_a_move_has_the_landlord_build_the_app_and_stops_the_old_one(moving):
    others, store = moving.others(), moving.docker.hosted[STORE]
    result = moving.move()
    assert result.answer is Answer.PASSED, result.reason
    new = moving.new
    assert (moving.runs_of(OLD), moving.runs_of(new)) == ([], [COMMIT])
    assert moving.serving() == [new]
    assert moving.gaps == []
    assert moving.built == [COMMIT]
    assert moving.record()["state"] == "moved"
    assert moving.created() == {
        "client": "client-a",
        "kind": "app",
        "uuid": new,
        "cpu_millicores": 500,
        "memory_mib": 256,
    }
    assert moving.others() == others
    assert moving.docker.hosted[STORE] == store


def test_the_new_application_is_set_as_the_old_one_was(moving):
    flags = {"is_literal": True, "is_buildtime": True, "comment": "made up"}
    moving.coolify.variables[OLD].append(variable("FLAGGED", "$HOME", **flags))
    moving.coolify.apps[OLD] |= {"ports_exposes": "3000,3001", "health_check_retries": 4}
    moving.moved()
    old, new = moving.coolify.apps[OLD], moving.coolify.apps[moving.new]
    assert moving.coolify.variables[moving.new] == moving.coolify.variables[OLD]
    for key in ("ports_exposes", "health_check_retries", "health_check_path", "limits_memory"):
        assert new[key] == old[key]
    assert new[RUN_OPTIONS] == ENTRY
    assert new["fqdn"] == ",".join(f"https://{each}" for each in SITES)
    assert old["fqdn"] is None


def test_the_old_application_is_stopped_only_once_the_new_one_serves(moving):
    moving.moved()
    moving.put_back()
    acts = [each for each in moving.hand.did if each[0] in ("stop", "record", "domains")]
    new = moving.new
    assert acts == [
        ("domains", OLD, 2),
        ("record", OLD),
        ("stop", new),
        ("domains", new, 0),
    ]


def test_an_app_that_moved_is_counted_as_the_landlords_to_build(moving):
    served, journal = moving.running.served, moving.running.launches.journal
    before = built_by_coolify(served.clients.read(), journal)
    moving.moved()
    assert built_by_coolify(served.clients.read(), journal) == before - 1
    own = own_app(journal, "client-a", NAME)
    assert own is not None
    assert (own.uuid, own.source.folder, own.source.dockerfile) == (moving.new, "web", "Dockerfile")


def test_the_way_back_has_coolify_build_the_app_and_stops_the_new_one(moving):
    others, first = moving.others(), moving.created()
    moving.moved()
    new = moving.new
    result = moving.put_back()
    assert result.answer is Answer.PASSED, result.reason
    assert (moving.runs_of(OLD), moving.runs_of(new)) == ([COMMIT], [])
    assert moving.serving() == [OLD]
    assert moving.gaps == []
    assert moving.record()["state"] == "back"
    assert moving.created() == first
    assert own_app(moving.running.launches.journal, "client-a", NAME) is None
    assert moving.coolify.apps[new]["fqdn"] is None
    assert moving.others() == others


def test_the_way_back_starts_what_runs_now_with_what_was_set_since(moving):
    moving.moved()
    assert moving.running.ask("/v1/deploy", {"resource": NAME, "commit": OTHER_COMMIT})[0] == 202
    asked = {"resource": NAME, "name": "THEME", "value": "made-up-light"}
    assert moving.running.ask("/v1/set-variable", asked)[0] == 200
    assert moving.running.ask("/v1/set-variable", asked | {"name": "ADDED"})[0] == 200
    assert moving.put_back().answer is Answer.PASSED
    assert moving.runs_of(OLD) == [OTHER_COMMIT]
    changed = {"THEME": "made-up-light", "ADDED": "made-up-light"}
    assert moving.values(OLD) == VARIABLES | changed
    assert moving.gaps == []


def test_an_app_that_was_taken_back_moves_again_to_the_same_application(moving):
    moving.moved()
    new, image = moving.new, moving.record()["source"]["image"]
    assert moving.put_back().answer is Answer.PASSED
    assert moving.move().answer is Answer.PASSED
    assert moving.new == new
    assert moving.record()["source"]["image"] == image
    assert moving.serving() == [new]
    assert moving.built == [COMMIT]
    assert moving.gaps == []


def test_a_new_application_that_was_deleted_since_is_made_again(moving):
    moving.moved()
    assert moving.put_back().answer is Answer.PASSED
    del moving.coolify.apps[moving.new]
    assert moving.move().answer is Answer.PASSED
    assert moving.serving() == [moving.new]


def test_show_prints_where_the_move_stands_and_changes_nothing(moving, capfd):
    moving.moved()
    before = moving.everything()
    capfd.readouterr()
    assert moving.show().examined == "the record says moved"
    [line] = [json.loads(each) for each in capfd.readouterr().out.splitlines()]
    assert (line["state"], line["old"], line["new"]) == ("moved", OLD, moving.new)
    assert moving.everything() == before


def test_an_app_with_no_move_has_none_to_show_or_take_back(moving):
    for act in (moving.show, moving.put_back):
        result = act()
        assert result.answer is Answer.FAILED
        assert "no move of the app" in result.reason
    assert moving.hand.did == []
