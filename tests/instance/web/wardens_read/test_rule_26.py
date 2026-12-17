"""Rule 26, the Warden's read's part: each part has only the access its job needs. Change
Manager's credential opens the Warden's read, as it opens every path (D-131), and nothing is read
without it. The Warden's checker is handed only the Warden's read, and the client's checker only
the client's: neither checker sees the other's path."""

import pytest

from tests.instance.web.wardens_read.conftest import WARDENS_RECORD


@pytest.mark.parametrize("credential", [None, "", "made-up-wrong-credential"])
def test_rule_26_the_wardens_read_is_opened_only_by_change_managers_credential(
    read, headers, at_decide, record, wardens_checker, credential
):
    at_decide("work-a")
    reads = record.reads
    response = read(sent_headers=headers(credential=credential))
    assert response.status_code == 403
    assert wardens_checker.asked == []
    assert record.reads == reads


def test_rule_26_each_checker_sees_only_its_own_read(
    read, headers, at_decide, token, wardens_token, checker, wardens_checker
):
    at_decide("work-a")
    assert read(WARDENS_RECORD).status_code == 200
    assert read("/record", headers(token=token)).status_code == 200
    assert wardens_checker.asked == [wardens_token]
    assert checker.asked == [token]
