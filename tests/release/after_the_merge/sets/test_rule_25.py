"""Rule 25 for the sets: each set names the member's app and its one setting, may act on the
work's member alone, and deletes nothing. A reply that acted on anything else raises by name. A
head that moved, on the first read or the second, asks no set or deploy after it."""

import pytest

from sds.identity_and_secrets import set_call
from sds.orchestrator.conveyor import StepKind
from sds.release.calls import ActedOnError
from sds.release.deploy import DEPLOY, HEAD
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import APP, HEADS, THE_PART
from tests.release.after_the_merge.sets.conftest import (
    FIRST,
    HEAD_AGAIN,
    SECOND,
    SET_FIRST,
    VALUES,
    Setting,
    headed,
    set_reply,
)
from tests.release.conftest import MEMBER, OTHER_MEMBER


def test_rule_25_each_set_names_the_members_app_and_its_one_setting():
    setting = Setting()
    setting.steps_to(DEPLOY)
    sets = [
        placed.call for placed in setting.landlord.placed if placed.call.name.startswith("the set")
    ]
    assert [set_call.asked(call.ask) for call in sets] == [
        (APP, FIRST, VALUES[FIRST]),
        (APP, SECOND, VALUES[SECOND]),
    ]
    assert {(call.may_act_on, call.may_delete) for call in sets} == {((MEMBER,), ())}


@pytest.mark.parametrize("acted_on", [(), (OTHER_MEMBER,), (MEMBER, OTHER_MEMBER)])
def test_rule_25_a_set_that_acted_on_anything_but_the_member_raises(acted_on):
    at = headed().reply(set_reply(FIRST, acted_on=acted_on), name=SET_FIRST)
    with pytest.raises(ActedOnError):
        run_with(at, THE_PART)


def moved_on(read):
    """On the conveyor, the head read named `read` answers another head, so the work is stuck."""
    setting = Setting()
    setting.answers = {read: HEADS["another"]}
    flow = setting.steps_to(read)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.STUCK
    assert setting.names()[-1] == read
    return setting


def test_rule_25_a_head_moved_before_the_sets_asks_no_set_or_deploy():
    setting = moved_on(HEAD)
    assert setting.landlord.placed == []


def test_rule_25_a_head_moved_after_the_sets_asks_no_deploy():
    setting = moved_on(HEAD_AGAIN)
    assert len(setting.sets_placed()) == 2
    assert [placed for placed in setting.landlord.placed if placed.call.name == DEPLOY] == []
