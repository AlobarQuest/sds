"""The read route's place says whether a closed work's record says it was merged but not deployed,
as `sds.release.not_deployed` judges it, beside `closed`: null when it couldn't check (D-143, D-145,
D-147; build quality 2). Every other field of the place is as it was."""

import pytest

from sds.orchestrator.calls import Reply
from tests.instance.web.client_paths.reading.merged_not_deployed.conftest import (
    CLOSED_AT_RELEASE,
    place_in_the_reply,
)
from tests.release.conftest import ANSWERS, MEMBER, MODULE_ACTOR, WORK, AtRelease, put_reply
from tests.release.not_deployed.conftest import closed
from tests.release.test_rule_30 import UNREADABLE


@pytest.mark.parametrize("answer", ["done", "already there"])
def test_a_merge_then_a_close_at_release_says_merged_but_not_deployed(answer):
    entries = closed(AtRelease().reply(put_reply(ANSWERS[answer])).entries())
    place = place_in_the_reply(entries)
    assert place == CLOSED_AT_RELEASE | {"merged_but_not_deployed": True}


def test_a_close_at_release_with_no_merge_says_false():
    place = place_in_the_reply(closed(AtRelease().entries()))
    assert place == CLOSED_AT_RELEASE | {"merged_but_not_deployed": False}


@pytest.mark.parametrize("text", UNREADABLE.values(), ids=UNREADABLE.keys())
def test_a_merge_reply_that_cant_be_read_says_null_and_never_false(text):
    reply = Reply(by=MODULE_ACTOR, data=text, acted_on=(MEMBER,))
    place = place_in_the_reply(closed(AtRelease().reply(reply).entries()))
    assert place == CLOSED_AT_RELEASE | {"merged_but_not_deployed": None}


def test_a_merge_then_a_close_says_so_on_the_read_route(read, make_flow):
    flow = make_flow(WORK)
    for entry in closed(AtRelease().reply(put_reply(ANSWERS["done"])).entries()):
        flow.record.add(entry)
    [shown] = read().json()["works"]
    assert shown["place"] == CLOSED_AT_RELEASE | {"merged_but_not_deployed": True}
