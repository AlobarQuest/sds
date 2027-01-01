"""Rule 18: a move to the landlord's build reaches one client's own application alone, and both of
its applications stay that client's: no list and no other client can have either."""

import pytest

from sds.checks.result import Answer
from sds.landlord.clients import ListError
from sds.landlord.journal import JournalError
from tests.landlord.move_build.conftest import NAME, OLD, OTHERS, OTHERS_NAME, SITES


def test_rule_18_the_other_clients_app_variables_and_records_never_change(moving):
    others = moving.others()
    for act in (moving.move, moving.put_back, moving.move):
        assert act().answer is Answer.PASSED
        assert moving.others() == others
    assert not [each for each in moving.hand.did if OTHERS in each]


@pytest.mark.parametrize(("client", "app"), [("client-a", OTHERS_NAME), ("client-b", NAME)])
def test_rule_18_no_clients_name_reaches_anothers_app(moving, client, app):
    moving.refused(client=client, app=app)


def _given_to_b(moving, uuid):
    listed = (moving.folder / "clients.toml").read_text()
    table = "[clients.client-b.apps]"
    assert table in listed
    return listed.replace(table, f'{table}\nmade-up-more = "{uuid}"').encode()


@pytest.mark.parametrize("which", ["old", "new"])
@pytest.mark.parametrize("state", ["moved", "back"])
def test_rule_18_no_list_gives_either_application_to_another_client(moving, which, state):
    moving.moved()
    if state == "back":
        assert moving.put_back().answer is Answer.PASSED
    uuid = OLD if which == "old" else moving.new
    with pytest.raises(ListError, match="client-b"):
        moving.running.served.clients.change(_given_to_b(moving, uuid))


def test_rule_18_no_list_is_put_in_place_while_a_moves_record_is_damaged(moving):
    moving.moved()
    (moving.state / "build-moves" / f"client-a.{NAME}.json").write_text("{")
    given = (moving.folder / "clients.toml").read_bytes() + b"\n"
    with pytest.raises((ListError, JournalError), match="landlord's build"):
        moving.running.served.clients.change(given)


def test_rule_18_a_domain_that_anothers_application_holds_is_left_with_it(moving):
    def taken():
        moving.coolify.apps[OTHERS]["fqdn"] = f"https://{SITES[1]}"

    moving.then = [taken]
    result = moving.move()
    assert "another resource holds a domain" in result.reason
    assert moving.coolify.apps[OTHERS]["fqdn"] == f"https://{SITES[1]}"
