"""Rule 30 for a closed work's record: the write's reply comes from outside SDS, so a reply that
can't be read, or that isn't the module's own, says couldn't check, by None, and never that the work
wasn't merged (build quality 2)."""

import pytest

from sds.modules.github.files_changed_call import MODULE
from sds.orchestrator.calls import Reply
from tests.release.conftest import (
    ANSWERS,
    CLIENT,
    MEMBER,
    MODULE_ACTOR,
    OTHER_MEMBER,
    AtRelease,
    put_reply,
)
from tests.release.not_deployed.conftest import closed, read
from tests.release.test_rule_30 import UNREADABLE


@pytest.mark.parametrize("text", UNREADABLE.values(), ids=UNREADABLE.keys())
def test_rule_30_an_unreadable_merge_reply_is_couldnt_check(text):
    reply = Reply(by=MODULE_ACTOR, data=text, acted_on=(MEMBER,))
    assert read(closed(AtRelease().reply(reply).entries())) is None


def test_rule_30_a_persons_merge_reply_is_couldnt_check():
    reply = put_reply(ANSWERS["done"], by=CLIENT)
    entries = AtRelease().reply(reply, stood_in_for=MODULE).entries()
    assert read(closed(entries)) is None


def test_rule_30_a_merge_reply_that_acted_on_another_member_is_couldnt_check():
    reply = put_reply(ANSWERS["done"], acted_on=(OTHER_MEMBER,))
    assert read(closed(AtRelease().reply(reply).entries())) is None


def test_rule_30_a_merge_reply_about_another_candidate_is_couldnt_check():
    reply = put_reply(ANSWERS["done"], candidate="6" * 40)
    assert read(closed(AtRelease().reply(reply).entries())) is None
