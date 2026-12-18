"""Rule 26, Change Manager's caller's part: it has only the access its job needs.

The caller holds where its credential is placed, never the credential: it reads the source once
at each call, and keeps the value only for that call. It offers no attribute that gives the
credential or its source.
"""

from sds.change_manager.caller import Caller
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import Taken


def test_rule_26_the_caller_holds_the_credentials_source_never_its_value(
    caller, instance, placed, token, read_body
):
    instance.replies(200, read_body)
    assert caller.read(token).taken is Taken.STORED
    assert vars(caller)["_credential"] is placed
    assert not any(isinstance(value, SecretValue) for value in vars(caller).values())


def test_rule_26_the_caller_offers_only_its_calls(caller):
    public = [name for name in dir(caller) if not name.startswith("_")]
    assert public == [
        "accept",
        "answer",
        "answer_onboarding",
        "check_credential",
        "mark_rotated",
        "read",
        "wardens_read",
    ]
    assert [name for name in dir(Caller) if not name.startswith("_")] == public
