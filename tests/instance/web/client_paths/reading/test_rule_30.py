"""Rule 30, the read route's part: the credential, then the login token, are checked before either
is used. A token that's refused, or that couldn't be checked, reads neither the client's members nor
the record; only a token the checker names reads them."""

import pytest

from tests.instance.web.client_paths.conftest import CantCheck, CountsCalls
from tests.record.reading.conftest import PORTFOLIO, asked_for


@pytest.mark.parametrize("authorization", [None, "Basic bWFkZS11cA==", "Bearer made-up-other"])
def test_rule_30_a_refused_token_reads_neither_members_nor_record(
    read, readable, headers, authorization
):
    members, record = CountsCalls(PORTFOLIO), CountsCalls(readable)
    response = read(headers(authorization=authorization), members=members, record=record)
    assert response.json() == {"taken": "refused", "refusal": "LOGIN_REFUSED"}
    assert (members.calls, record.calls) == (0, 0)


def test_rule_30_a_token_that_couldnt_be_checked_reads_neither(read, readable):
    members, record = CountsCalls(PORTFOLIO), CountsCalls(readable)
    response = read(checker=CantCheck(), members=members, record=record)
    assert response.status_code == 503
    assert (members.calls, record.calls) == (0, 0)


def test_rule_30_the_token_is_checked_once_and_then_both_are_read(
    read, readable, checker, token, make_flow
):
    asked_for(make_flow("work-a"))
    members, record = CountsCalls(PORTFOLIO), CountsCalls(readable)
    assert read(members=members, record=record).status_code == 200
    assert checker.asked == [token]
    assert members.calls == 1
    assert record.calls > 0


def test_rule_30_a_credential_that_doesnt_open_comes_before_the_token(read, headers, checker):
    response = read(headers(credential="made-up-wrong-credential"))
    assert response.status_code == 403
    assert checker.asked == []
