"""Rule 18, for a role's password: the landlord changes the one role its own list gives the asking
client's record, and refuses every other name in the same words, with nothing run."""

import pytest

from sds.identity_and_secrets.landlord_replies import is_the_refusal
from sds.identity_and_secrets.landlord_role_password import ROLE_PASSWORD_PATH
from tests.landlord.conftest import record_table
from tests.landlord.role_password.conftest import CONTAINER, RECORD, VERIFIER


def test_rule_18_the_database_and_the_role_are_the_lists(database):
    database.list(record_table(role="made_up_role"))
    assert database.ask() == (200, b'{"resource": "client-a-record"}')
    [(container, command)] = database.docker.executed
    assert container == CONTAINER
    assert command[-2:] == ("postgres", "made_up_role")


@pytest.mark.parametrize("resource", ["client-b-record", "a-web-app", "a-web", "not-listed"])
def test_rule_18_every_other_name_is_refused_and_nothing_is_run(database, resource):
    status, reply = database.ask(resource)
    assert (status, is_the_refusal(reply)) == (403, True)
    assert database.docker.executed == []


@pytest.mark.parametrize("more", [{"role": "postgres"}, {"host": "db"}, {"database": "postgres"}])
def test_rule_18_an_ask_that_names_a_role_or_a_host_is_malformed(database, more):
    body = {"resource": RECORD, "verifier": VERIFIER} | more
    assert database.landlord.ask(ROLE_PASSWORD_PATH, body)[0] == 400
    assert database.docker.executed == []
