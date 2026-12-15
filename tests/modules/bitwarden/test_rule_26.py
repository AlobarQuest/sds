"""Rule 26, the Bitwarden account's part: it has only the access its job needs.

The account holds where the token is placed, never the token: it reads the source at each login,
and keeps the value only for that call. The store, the writer, and the temporary secrets' part
each hold only their account, and none offers the token.
"""

from sds.identity_and_secrets.store import Read, read
from sds.identity_and_secrets.values import SecretValue


def test_rule_26_the_account_holds_the_tokens_source_never_its_value(made):
    made.holds("database_password")
    store = made.store()
    assert read(store, made.client, "database_password").answer is Read.THE_VALUE
    account = store._account
    assert account._token is made.source
    held = [getattr(account, name) for name in type(account).__slots__ if name != "_session"]
    assert not any(isinstance(value, SecretValue) for value in held)


def test_rule_26_no_part_offers_the_token(made):
    for part in (made.store(), made.writer(), made.temporary()):
        public = [name for name in dir(part) if not name.startswith("_")]
        assert not any("token" in name for name in public), public
        assert all(made.token.reveal() not in repr(getattr(part, name)) for name in public)
