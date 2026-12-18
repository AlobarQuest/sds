"""Rule 18, the migrate ask's part: the landlord runs a migration only for an app and a database
that are both on the asking client's own list. Another client's app or database, or a name on no
list, is the one refusal, and nothing is fetched, built, or run."""

import pytest

from tests.landlord.migrations.conftest import REFUSAL, migrate_body


@pytest.mark.parametrize(
    "changed",
    [
        {"app": "b-web-app"},
        {"resource": "b-database"},
        {"app": "no-such-app"},
        {"resource": "no-such-database"},
        {"resource": "a-web-app"},
    ],
)
def test_rule_18_an_app_or_database_not_on_the_clients_list_is_refused(migrating, changed):
    assert migrating.ask(migrate_body(**changed)) == (403, REFUSAL)
    assert migrating.code.asked == []
    assert migrating.docker.builds == [] and migrating.docker.created_runs == []


def test_rule_18_a_client_the_list_no_longer_gives_is_refused_its_own_names(migrating):
    clients = migrating.running.paths["clients"]
    clients.write_text(clients.read_text().replace("[clients.client-b", "[clients.client-z"))
    body = migrate_body(app="b-web-app", resource="b-database")
    assert migrating.ask(body, client="client-b") == (403, REFUSAL)
    assert migrating.docker.builds == []
