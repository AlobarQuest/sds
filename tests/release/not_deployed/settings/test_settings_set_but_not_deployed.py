"""Which settings a closed work's record says Release set and didn't deploy (D-160): each set
answered set, by name, in order, and none once Release gave its done line."""

from sds.orchestrator.place import where_it_stands
from sds.release.deploy import DEPLOY, HEAD, READ
from sds.release.settings_not_deployed import settings_set_but_not_deployed
from tests.release.after_the_merge.deploys.conftest import HEADS, REFUSED
from tests.release.after_the_merge.sets.conftest import (
    FIRST,
    HEAD_AGAIN,
    REFUSED_SET,
    SECOND,
    SET_FIRST,
    SET_SECOND,
)
from tests.release.not_deployed.settings.conftest import ran_to, read_closed


def test_both_set_and_a_moved_head_after_them_names_both():
    setting = ran_to(HEAD_AGAIN, {HEAD_AGAIN: HEADS["another"]}, steps=2)
    assert setting.stuck() != []
    assert read_closed(setting) == (FIRST, SECOND)


def test_a_refused_set_names_those_set_before_it():
    setting = ran_to(SET_SECOND, {SET_SECOND: REFUSED_SET}, steps=2)
    assert read_closed(setting) == (FIRST,)


def test_a_refused_deploy_after_the_sets_names_both():
    setting = ran_to(DEPLOY, {DEPLOY: REFUSED}, steps=2)
    assert read_closed(setting) == (FIRST, SECOND)


def test_a_refused_first_set_names_none():
    setting = ran_to(SET_FIRST, {SET_FIRST: REFUSED_SET}, steps=2)
    assert read_closed(setting) == ()


def test_a_head_moved_before_any_set_names_none():
    setting = ran_to(HEAD, {HEAD: HEADS["another"]}, steps=2)
    assert read_closed(setting) == ()


def test_release_done_names_none():
    setting = ran_to(READ, steps=2)
    assert setting.release_lines() != []
    assert read_closed(setting) == ()


def test_work_not_closed_at_release_names_none():
    setting = ran_to(HEAD_AGAIN, {HEAD_AGAIN: HEADS["another"]}, steps=2)
    entries = setting.flow.record.entries(setting.flow.work)
    place = where_it_stands(setting.flow.work, entries)
    assert place is not None
    assert settings_set_but_not_deployed(place, entries) == ()
