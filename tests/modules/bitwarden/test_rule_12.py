"""Rule 12, the Bitwarden store's part: a store serves one client, and reads nothing for another.

A name asked for another client is refused through `read` before Bitwarden is built, logged in to,
or asked. Bitwarden's own scoping (each client's machine account reads only its client's project)
is set up outside the code, and the store checks each reply's project (`test_store.py`); one
client's secrets rotated alone waits for an instance (step 6).
"""

import pytest

from sds.identity_and_secrets.store import Read, read
from sds.members_and_directives.people import Client


def test_rule_12_another_clients_name_is_refused_before_bitwarden_is_asked(made):
    made.holds("database_password")
    store = made.store()
    other = Client("another_client", "made-up identification")
    with pytest.raises(PermissionError):
        read(store, other, "database_password")
    assert made.built_for == []
    assert made.sdk.calls == []


def test_rule_12_the_store_answers_only_for_the_client_it_was_built_for(made):
    made.holds("database_password")
    store = made.store()
    assert store.client == made.client
    assert read(store, made.client, "database_password").answer is Read.THE_VALUE
