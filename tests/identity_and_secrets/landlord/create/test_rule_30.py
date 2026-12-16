"""Rule 30, the creates' part: the landlord's reply to a create is checked whole before it's used.
Created is exactly `{"resource"}`, the name asked; a refusal is exactly one of the landlord's
refusals. Anything else couldn't check, and the landlord's text never reaches a reason."""

import pytest

from sds.identity_and_secrets.landlord_create_reply import Create
from sds.identity_and_secrets.outbound import NoAnswer
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.create.conftest import KINDS

MARKER = "zz-create-marker"


@pytest.mark.parametrize(
    "status, body",
    [
        (200, {"resource": "another-name"}),
        (200, {"resource": "a-new-app", "uuid": MARKER}),
        (200, {}),
        (200, [MARKER]),
        (200, b"not json " + MARKER.encode()),
        (201, {"resource": "a-new-app"}),
        (403, {"refused": MARKER}),
        (403, {"refused": "not_a_name"}),
        (403, {"refused": "not_on_the_list", "why": MARKER}),
        (500, {"error": MARKER}),
        (401, b""),
    ],
)
def test_rule_30_a_reply_not_of_the_contract_is_couldnt_check(creates, landlord, status, body):
    landlord.answer(reply(status, body))
    answer = creates.create_app(KINDS["app"][1]())
    assert answer.answer is Create.COULDNT_CHECK
    assert (answer.resource, answer.refusal) == (None, None)
    assert MARKER not in answer.reason


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_rule_30_created_for_another_name_is_never_created(creates, landlord, kind):
    _, made, method = KINDS[kind]
    landlord.answer(reply(200, {"resource": "another-name"}))
    assert method(creates, made()).answer is Create.COULDNT_CHECK


def test_rule_30_no_answer_is_couldnt_check(creates, landlord):
    landlord.raises = NoAnswer("the landlord timed out")
    assert creates.create_app(KINDS["app"][1]()).answer is Create.COULDNT_CHECK
