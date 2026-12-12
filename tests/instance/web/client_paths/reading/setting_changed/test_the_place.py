"""The read route's place says whether a setting was changed but not deployed (D-160): true when
Release set one and didn't deploy, false when it set none, and null when it can't tell."""

import pytest

from sds.release.deploy import HEAD
from tests.instance.web.client_paths.reading.merged_not_deployed.conftest import place_in_the_reply
from tests.release.after_the_merge.deploys.conftest import HEADS
from tests.release.after_the_merge.sets.conftest import (
    HEAD_AGAIN,
    REFUSED_SET,
    SET_FIRST,
    SET_SECOND,
)
from tests.release.not_deployed.conftest import closed
from tests.release.not_deployed.settings.conftest import ran_to

FIELD = "setting_changed_but_not_deployed"


def place_of(setting):
    return place_in_the_reply(closed(setting.flow.record.entries(setting.flow.work)))


@pytest.mark.parametrize(
    ("name", "answer"),
    [(HEAD_AGAIN, HEADS["another"]), (SET_SECOND, REFUSED_SET)],
    ids=["a head moved after the sets", "the second set refused"],
)
def test_a_setting_set_then_a_close_says_true(name, answer):
    place = place_of(ran_to(name, {name: answer}, steps=2))
    assert place[FIELD] is True
    assert place["merged_but_not_deployed"] is True


@pytest.mark.parametrize(
    ("name", "answer"),
    [(HEAD, HEADS["another"]), (SET_FIRST, REFUSED_SET)],
    ids=["a head moved before the sets", "the first set refused"],
)
def test_no_setting_set_then_a_close_says_false(name, answer):
    assert place_of(ran_to(name, {name: answer}, steps=2))[FIELD] is False


def test_a_set_with_no_reply_says_null_never_false():
    assert place_of(ran_to(SET_FIRST, {SET_FIRST: None}, steps=0))[FIELD] is None
