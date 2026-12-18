"""Rule 30, the migrate ask's part: its body is checked against its contract before use. A command
the npm module doesn't declare, a commit that isn't 40 lowercase hex characters, a name or ask id
of another shape, a value that isn't text, and a key added or missing are each `400`, and nothing
is fetched, built, or run."""

import pytest

from tests.landlord.migrations.conftest import migrate_body


@pytest.mark.parametrize(
    "changed",
    [
        {"command": "test"},
        {"command": "npm run migrate"},
        {"command": "MIGRATE"},
        {"commit": "0123456789abcdef"},
        {"commit": "0123456789ABCDEF0123456789ABCDEF01234567"},
        {"commit": "g" * 40},
        {"commit": 7},
        {"app": "Not A Name"},
        {"ask_id": "Not An Id"},
        {"resource": ["a-database"]},
        {"host": "db.example.test"},
    ],
)
def test_rule_30_an_ask_not_of_its_contract_is_malformed_and_runs_nothing(migrating, changed):
    assert migrating.ask(migrate_body(**changed))[0] == 400
    assert migrating.code.asked == [] and migrating.docker.builds == []


def test_rule_30_an_ask_missing_a_key_is_malformed(migrating):
    body = migrate_body()
    del body["command"]
    assert migrating.ask(body)[0] == 400
    assert migrating.docker.builds == []
