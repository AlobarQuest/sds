"""Rule 21, the set ask's part: asking again does no harm.

Setting the same variable to the same value again leaves it as it was, so each ask sends its own
POST and each is answered set; there's no "unchanged" answer. The caller reads the placed credential
once for each ask, and keeps neither the credential nor the value between asks.
"""

from sds.identity_and_secrets.landlord_set import SetVariable
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import RESOURCE_NAME
from tests.identity_and_secrets.landlord.set.conftest import VALUE, VARIABLE


def test_rule_21_asking_twice_sends_two_posts_each_answered_set(set_variable, landlord):
    first, second = set_variable(), set_variable()
    assert [sent.method for sent in landlord.sent] == ["POST", "POST"]
    assert landlord.sent[0].json == landlord.sent[1].json
    for answer in (first, second):
        assert answer.answer is SetVariable.SET
        assert (answer.resource, answer.name) == (RESOURCE_NAME, VARIABLE)


def test_rule_21_the_placed_credential_is_read_once_for_each_ask(set_variable, placed):
    set_variable()
    assert placed.reads == 1
    set_variable()
    assert placed.reads == 2


def test_rule_21_an_ask_after_one_that_got_no_answer_is_sent_again(set_variable, landlord):
    landlord.raises = TimeoutError("timed out")
    assert set_variable().answer is SetVariable.COULDNT_CHECK
    landlord.raises = None
    assert set_variable().answer is SetVariable.SET
    assert len(landlord.sent) == 2


def test_rule_21_the_caller_holds_neither_the_credential_nor_the_value_after_a_set(
    caller, set_variable
):
    set_variable()
    held = vars(caller).values()
    assert not any(isinstance(each, SecretValue) for each in held)
    assert all(VALUE not in repr(each) for each in held)
