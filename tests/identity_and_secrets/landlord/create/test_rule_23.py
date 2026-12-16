"""Rule 23, the creates' part: the landlord credential goes only into the Authorization header,
and never into a reason, the body, or a `repr`."""

from sds.identity_and_secrets.outbound import NoAnswer
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, reply
from tests.identity_and_secrets.landlord.create.conftest import app_ask


def test_rule_23_the_credential_is_scrubbed_from_a_reason(creates, landlord):
    landlord.raises = NoAnswer(f"the landlord echoed {CREDENTIAL}")
    answer = creates.create_app(app_ask())
    assert CREDENTIAL not in answer.reason
    assert CREDENTIAL not in repr(answer)
    assert CREDENTIAL not in repr(creates)


def test_rule_23_the_credential_is_only_in_the_authorization_header(creates, landlord):
    landlord.answer(reply(200, {"resource": "a-new-app"}))
    creates.create_app(app_ask())
    [sent] = landlord.sent
    assert CREDENTIAL.encode() not in sent.body
    assert [k for k, v in sent.headers.items() if CREDENTIAL in v] == ["Authorization"]
