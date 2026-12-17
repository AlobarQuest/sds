"""Rule 18, the backup's part: the landlord backs up a database only for the client whose list
names it, on its own knowledge. Another client's database, a name on no list, and any name for a
client the list no longer gives are each the one refusal, and nothing is dumped or stored."""

import json

from tests.landlord.backups.conftest import REFUSAL, backup_body
from tests.landlord.hosting_asks.conftest import take_off_the_list


def _refused_and_untouched(backing, status, reply):
    assert (status, json.loads(reply)) == (403, REFUSAL)
    assert backing.dumped == []
    assert backing.storage.calls == []


def test_rule_18_another_clients_database_is_refused(backing):
    _refused_and_untouched(backing, *backing.ask(backup_body(resource="b-database")))


def test_rule_18_a_name_on_no_list_is_refused(backing):
    _refused_and_untouched(backing, *backing.ask(backup_body(resource="no-such-database")))


def test_rule_18_an_app_of_the_clients_own_isnt_a_database_and_is_refused(backing):
    _refused_and_untouched(backing, *backing.ask(backup_body(resource="a-web-app")))


def test_rule_18_a_client_taken_off_the_list_is_refused(backing):
    take_off_the_list(backing.running, "client-a")
    _refused_and_untouched(backing, *backing.ask(backup_body()))


def test_rule_18_each_client_is_backed_up_into_its_own_bucket_with_its_own_credential(backing):
    assert backing.ask(backup_body())[0] == 200
    assert backing.ask(backup_body(resource="b-database"), client="client-b")[0] == 200
    puts = [(bucket, key_id) for what, bucket, key_id, _ in backing.storage.calls if what == "put"]
    assert puts == [
        ("sds-client-a", backing.credentials["client-a"][0]),
        ("sds-client-b", backing.credentials["client-b"][0]),
    ]
    assert backing.dumped == ["dbuuida1", "dbuuidb1"]
