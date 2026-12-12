"""Rule 23 for the close's account of work with settings: it names each setting set, never its
value, nor the landlord's words."""

from sds.intake.answers import STORED
from tests.orchestrator.closed_entry_text.conftest import close
from tests.orchestrator.closed_entry_text.settings_set.conftest import the_close
from tests.release.after_the_merge.sets.conftest import REFUSED_SET, SET_SECOND, VALUE_MARK
from tests.release.not_deployed.settings.conftest import ran_to


def test_rule_23_the_account_names_the_settings_set_and_holds_no_value():
    setting = ran_to(SET_SECOND, {SET_SECOND: REFUSED_SET}, steps=2)
    assert close(setting.flow) == STORED
    account = the_close(setting).account
    assert account is not None
    assert "PAGE_SIZE" in account
    assert VALUE_MARK not in account
    assert REFUSED_SET.refusal is not None
    assert REFUSED_SET.refusal.value not in account
