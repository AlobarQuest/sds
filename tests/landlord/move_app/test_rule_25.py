"""Rule 25: a move and a put-back act only on the app and the databases approved, and say what
they'll do, and what they'll remove, before they do it."""

from sds.landlord.coolify_labels import APP_LABEL
from sds.landlord.created import created_record
from tests.landlord.conftest import COMMIT, log_lines
from tests.landlord.move_app.conftest import (
    APPS_NAME,
    DATABASES_NAME,
    OURS,
    PIN,
    SHARED,
)
from tests.landlord.take_over.conftest import APP, DATABASE

NEIGHBOUR = "0d" * 32


def _in_order(moving, capsys, act):
    """The log's lines and the command's acts, each act after what was said before it."""
    order = []
    does = moving.hand.does

    def noted(*done):
        if moving.hand.is_the_commands:
            order.extend(log_lines(capsys.readouterr()))
            order.append(done)
        does(*done)

    moving.hand.does = noted
    act()
    return order


def test_rule_25_a_move_says_what_it_will_do_before_it_does_it(moving, capsys):
    first, *after = _in_order(moving, capsys, moving.move)
    assert first["event"] == "what the move will do"
    assert (first["app"], first["databases"], first["commit"]) == (APP, [DATABASE], COMMIT)
    assert (first["leaves"], first["joins"]) == (SHARED, OURS)
    assert after[0] == ("write", "prepared")


def test_rule_25_a_put_back_names_what_it_removes_before_it_removes_it(moving, capsys):
    moving.moved()
    capsys.readouterr()
    order = _in_order(moving, capsys, moving.put_back)
    assert order[0]["event"] == "what the put-back will do"
    assert order[0]["pin"] == PIN
    assert order[0]["removes_records_of"] == [APPS_NAME, DATABASES_NAME]
    for name in (APPS_NAME, DATABASES_NAME):
        before = order[order.index(("forget", name)) - 1]
        assert (before["event"], before["name"]) == (
            "the landlord's record of a resource is removed",
            name,
        )


def test_rule_25_a_container_beside_it_is_never_touched(moving):
    moving.runs_beside(container=NEIGHBOUR, labels={APP_LABEL: "anotheruuid1"})
    before = moving.docker.hosted[NEIGHBOUR]
    moving.moved().put_back()
    assert moving.docker.hosted[NEIGHBOUR] == before
    assert "other-app" not in {name for _, name, _ in moving.docker.moved}


def test_rule_25_a_record_that_isnt_the_moves_own_is_never_removed(moving):
    moving.moved()
    journal = moving.landlord.launches.journal
    journal.write_created(APPS_NAME, created_record("client-a", "app", "anotheruuid1", 1, 1))
    moving.put_back()
    assert [name.removeprefix("client-a.") for name in moving.created()] == [APPS_NAME]
