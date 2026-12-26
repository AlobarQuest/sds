"""Rule 7 on the pages: only the client changes a directive or a version limit. The Warden's view
has no form and no route that takes one, and neither login opens the other's page. The client's
session sends no switch of a house rule."""

import pytest

from sds.change_manager.directive_pages import CHANGE_PATH
from sds.change_manager.house_rule_pages import SWITCH_PATH, WARDENS_DIRECTIVES_PATH
from sds.change_manager.sign_in_parts import DIRECTIVES_PATH, WARDENS_PATH
from tests.change_manager.directives.conftest import A_CHANGE, A_SWITCH
from tests.members_and_directives.changes_in_force.conftest import THE_NAME


def test_rule_7_the_wardens_session_changes_nothing(wardens_browser, member_record):
    assert wardens_browser.post(A_CHANGE, to=CHANGE_PATH).status_code == 401
    assert member_record.changes() == []


@pytest.mark.parametrize("path", [WARDENS_DIRECTIVES_PATH, f"{WARDENS_PATH}{CHANGE_PATH}"])
def test_rule_7_no_path_of_the_wardens_view_takes_a_change(wardens_browser, member_record, path):
    client = wardens_browser.client
    client.cookies.clear()
    response = client.post(path, data=A_CHANGE, headers={"Cookie": wardens_browser.cookie})
    assert response.status_code in (404, 405)
    assert member_record.changes() == []


def test_rule_7_each_session_opens_only_its_own_page(browser, wardens_browser):
    assert wardens_browser.get(DIRECTIVES_PATH).status_code == 401
    shown = browser.get(WARDENS_DIRECTIVES_PATH)
    assert THE_NAME.name not in shown.text
    assert "Sign in as the Warden" in shown.text


def test_rule_7_the_clients_session_switches_no_house_rule(browser, member_record):
    kept = list(member_record.kept)
    assert browser.post(A_SWITCH, to=SWITCH_PATH).status_code == 401
    assert browser.post(A_SWITCH).status_code == 400
    assert member_record.kept == kept
