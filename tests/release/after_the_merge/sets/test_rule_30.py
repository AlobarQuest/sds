"""Rule 30 for the sets: a set's reply is read strictly. One that can't be read, or is about
another app or setting, is couldn't check, raised by name, and never read as set."""

import pytest

from sds.identity_and_secrets import set_call
from sds.orchestrator.calls import Reply
from sds.release.calls import CouldntCheckError
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import APP, THE_PART
from tests.release.after_the_merge.sets.conftest import (
    FIRST,
    SECOND,
    SET_FIRST,
    headed,
    is_set,
    set_reply,
)
from tests.release.conftest import MEMBER, MODULE_ACTOR, WORK

UNREAD = {
    "empty": ("", set_call.NOT_AN_OBJECT),
    "not JSON": ("set", set_call.NOT_AN_OBJECT),
    "a list": ("[]", set_call.NOT_AN_OBJECT),
    "an unknown answer": (
        '{"resource":"app-a-web","name":"PAGE_SIZE","answer":"done"}',
        set_call.NOT_AN_ANSWER,
    ),
    "a key too many": (
        '{"resource":"app-a-web","name":"PAGE_SIZE","answer":"set","value":"50"}',
        set_call.NOT_ITS_KEYS,
    ),
    "an unknown refusal": (
        '{"resource":"app-a-web","name":"PAGE_SIZE","answer":"refused","refused":"no"}',
        set_call.NOT_A_REFUSAL,
    ),
}


@pytest.mark.parametrize("what", UNREAD.keys())
def test_rule_30_a_set_reply_that_cant_be_read_is_couldnt_check_never_set(what):
    data, reason = UNREAD[what]
    reply = Reply(by=MODULE_ACTOR, data=data, acted_on=(MEMBER,))
    with pytest.raises(CouldntCheckError) as raised:
        run_with(headed().reply(reply, name=SET_FIRST), THE_PART)
    assert str(raised.value) == f"{WORK}: Release couldn't check the set's reply, because {reason}"


@pytest.mark.parametrize(
    "reply",
    [
        set_reply(SECOND, is_set(APP, SECOND)),
        set_reply(FIRST, is_set("app-b-web", FIRST), "app-b-web"),
    ],
    ids=["another setting", "another app"],
)
def test_rule_30_a_set_of_another_setting_or_app_is_couldnt_check(reply):
    with pytest.raises(CouldntCheckError) as raised:
        run_with(headed().reply(reply, name=SET_FIRST), THE_PART)
    assert str(raised.value).endswith(set_call.NOT_ASKED)
