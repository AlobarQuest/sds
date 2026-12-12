"""Rule 30 and build quality 2 for which settings were set: a set whose reply can't be read, that
the module itself couldn't check, or that has no reply yet, leaves it unknown, so the read is
couldn't check (None), never "not set"."""

import pytest

from sds.orchestrator.calls import Reply
from tests.release.after_the_merge.sets.conftest import COULDNT_SET, SET_FIRST, SET_SECOND
from tests.release.conftest import MEMBER, MODULE_ACTOR
from tests.release.not_deployed.settings.conftest import ran_to, read_closed

UNREAD = Reply(by=MODULE_ACTOR, data="not JSON", acted_on=(MEMBER,))


@pytest.mark.parametrize(
    ("name", "answer", "steps"),
    [
        (SET_FIRST, None, 0),
        (SET_FIRST, COULDNT_SET, 1),
        (SET_SECOND, None, 0),
    ],
    ids=["no reply to the first", "the first couldn't check", "no reply to the second"],
)
def test_rule_30_a_set_it_cant_tell_of_is_couldnt_check_never_not_set(name, answer, steps):
    setting = ran_to(name, {name: answer}, steps=steps)
    assert read_closed(setting) is None


def test_rule_30_a_set_reply_that_cant_be_read_is_couldnt_check():
    setting = ran_to(SET_FIRST, steps=0)
    setting.landlord.answer = lambda placed: UNREAD
    setting.flow.step()
    assert read_closed(setting) is None
