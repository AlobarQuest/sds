"""Rule 6 and D-160 for the Warden's close at Release of work with settings: its account says which
settings Release had set and hadn't deployed, by name, and says couldn't check when it can't tell,
never that none was set."""

from sds.intake.answers import STORED
from sds.release.deploy import DEPLOY, HEAD
from tests.orchestrator.closed_entry_text.conftest import close
from tests.orchestrator.closed_entry_text.settings_set.conftest import (
    COULDNT_CHECK_THE_SETS,
    MERGED,
    account,
    set_and_not_deployed,
    the_close,
)
from tests.release.after_the_merge.deploys.conftest import HEADS, REFUSED
from tests.release.after_the_merge.sets.conftest import (
    HEAD_AGAIN,
    REFUSED_SET,
    SET_FIRST,
    SET_SECOND,
)
from tests.release.not_deployed.settings.conftest import ran_to


def test_rule_6_a_close_of_work_stuck_after_the_sets_names_each_setting_set():
    setting = ran_to(HEAD_AGAIN, {HEAD_AGAIN: HEADS["another"]}, steps=2)
    assert close(setting.flow) == STORED
    assert the_close(setting).account == set_and_not_deployed("PAGE_SIZE, THEME")


def test_rule_6_a_close_of_work_stuck_on_a_refused_deploy_names_each_setting_set():
    setting = ran_to(DEPLOY, {DEPLOY: REFUSED}, steps=2)
    assert close(setting.flow) == STORED
    assert the_close(setting).account == set_and_not_deployed("PAGE_SIZE, THEME")


def test_rule_6_a_refused_sets_close_names_those_set_before_it():
    setting = ran_to(SET_SECOND, {SET_SECOND: REFUSED_SET}, steps=2)
    assert close(setting.flow) == STORED
    assert the_close(setting).account == set_and_not_deployed("PAGE_SIZE")


def test_rule_6_a_close_with_no_setting_set_says_only_the_merge():
    setting = ran_to(HEAD, {HEAD: HEADS["another"]}, steps=2)
    assert close(setting.flow) == STORED
    assert the_close(setting).account == MERGED


def test_rule_6_an_account_that_cant_tell_whether_a_setting_was_set_says_couldnt_check():
    setting = ran_to(SET_FIRST, {SET_FIRST: None}, steps=0)
    assert account(setting) == COULDNT_CHECK_THE_SETS
