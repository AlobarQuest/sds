"""Rule 23, the creates' part: the landlord credential goes only into the Authorization header,
and never into a reason, the body, or a `repr`."""

import pytest

from sds.identity_and_secrets.landlord_create_caller import CreateCaller
from sds.identity_and_secrets.landlord_create_reply import Create
from sds.identity_and_secrets.outbound import NoAnswer, Outbound
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, HOST, TIMEOUT, reply
from tests.identity_and_secrets.landlord.create.conftest import app_ask


def test_rule_23_the_credential_is_scrubbed_from_a_reason(creates, landlord):
    landlord.raises = NoAnswer(f"the landlord echoed {CREDENTIAL}")
    answer = creates.create_app(app_ask())
    assert CREDENTIAL not in answer.reason
    assert CREDENTIAL not in repr(answer)
    assert CREDENTIAL not in repr(creates)


def test_rule_23_a_guards_reason_that_holds_the_credential_is_scrubbed(placed, landlord):
    class Repeats(Outbound):
        def send(self, *args, credential, **kwargs):
            raise NoAnswer(f"no answer to {credential.reveal()}")

    guard = Repeats(landlord, sleep=lambda _seconds: None)
    answer = CreateCaller(HOST, placed, guard, timeout=TIMEOUT).create_app(app_ask())
    assert answer.answer is Create.COULDNT_CHECK
    assert "no answer to" in answer.reason
    assert CREDENTIAL not in answer.reason


@pytest.mark.parametrize("status", [200, 403, 500])
def test_rule_23_a_reply_that_echoes_the_credential_gives_a_reason_without_it(
    creates, landlord, status
):
    landlord.answer(reply(status, {"refused": CREDENTIAL, "resource": CREDENTIAL}))
    answer = creates.create_app(app_ask())
    assert answer.answer is Create.COULDNT_CHECK
    assert answer.reason
    assert CREDENTIAL not in repr(answer)


def test_rule_23_the_credential_is_only_in_the_authorization_header(creates, landlord):
    landlord.answer(reply(200, {"resource": "a-new-app"}))
    creates.create_app(app_ask())
    [sent] = landlord.sent
    assert CREDENTIAL.encode() not in sent.body
    assert [k for k, v in sent.headers.items() if CREDENTIAL in v] == ["Authorization"]
