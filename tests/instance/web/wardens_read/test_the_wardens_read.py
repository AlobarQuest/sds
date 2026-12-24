"""The Warden's reads, `GET /warden/record` and the paths under it (HQ decisions D-128 and D-131):
with the Warden's login token, the works of this instance's client, in the form the client's reads
give them. It takes no other login: the client's token is refused here, and the Warden's on the
client's read. A token that couldn't be checked reads nothing and is couldn't check, never a
read."""

import pytest

from sds.members_and_directives.coverage import Unread
from tests.instance.web.client_paths.conftest import CantCheck
from tests.instance.web.wardens_read.conftest import (
    A_PAGE,
    COULDNT_CHECK,
    LOGIN_REFUSED,
    ONE_WORK,
    THE_CLIENTS_PERSON,
    WARDENS_RECORD,
    Counts,
)


def answered(response):
    return response.status_code, response.json()


def test_the_wardens_token_reads_every_work_as_the_clients_read_gives_it(
    read, headers, at_decide, token
):
    at_decide("work-a")
    at_decide("work-b")
    response = read()
    assert response.status_code == 200
    assert [work["work"] for work in response.json()["works"]] == ["work-a", "work-b"]
    assert response.json() == read("/record?page=1", headers(token=token)).json()
    clients = read("/record/work?work=work-a", headers(token=token)).json()
    assert clients["work"]["work"] == "work-a"
    # Each read says what its own reader may do.
    wardens = read(ONE_WORK).json()
    assert (clients["work"]["place"].pop("may_do"), wardens["work"]["place"].pop("may_do")) == (
        ["cancel"],
        [],
    )
    assert wardens == clients
    assert response.headers["cache-control"] == "no-store"


def test_the_clients_token_is_refused_on_the_wardens_read_by_the_wardens_checker(
    read, headers, at_decide, token, checker, wardens_checker
):
    at_decide("work-a")
    assert answered(read(sent_headers=headers(token=token))) == (400, LOGIN_REFUSED)
    assert wardens_checker.asked == [token]
    assert checker.asked == []


def test_the_wardens_token_is_refused_on_the_clients_read_by_the_clients_checker(
    read, at_decide, wardens_token, checker, wardens_checker
):
    at_decide("work-a")
    assert answered(read("/record?page=1")) == (400, LOGIN_REFUSED)
    assert checker.asked == [wardens_token]
    assert wardens_checker.asked == []


def test_a_checker_that_couldnt_check_reads_nothing_and_is_couldnt_check(
    application_with, headers, at_decide, record
):
    at_decide("work-a")
    reads = record.reads
    response = application_with(wardens_checker=CantCheck()).get(A_PAGE, headers=headers())
    assert answered(response) == (503, COULDNT_CHECK)
    assert record.reads == reads


def test_a_login_the_wardens_checker_names_as_the_clients_couldnt_check(
    application_with, headers, at_decide, wardens_token
):
    at_decide("work-a")
    names_the_client = Counts(wardens_token, THE_CLIENTS_PERSON)
    response = application_with(wardens_checker=names_the_client).get(A_PAGE, headers=headers())
    assert answered(response) == (503, COULDNT_CHECK)


@pytest.mark.parametrize("given", [Unread("made-up reason"), "not a portfolio"])
def test_members_that_cant_be_read_are_couldnt_check(application_with, headers, at_decide, given):
    at_decide("work-a")
    response = application_with(members=lambda: given).get(A_PAGE, headers=headers())
    assert answered(response) == (503, COULDNT_CHECK)


def test_the_read_is_logged_as_the_wardens_by_how_many_works_it_gave(read, at_decide, capsys):
    at_decide("work-a")
    capsys.readouterr()
    read()
    [line] = [line for line in capsys.readouterr().out.splitlines() if "read" in line]
    assert "Warden's path read" in line
    assert f"path={WARDENS_RECORD}" in line
    assert "works=1" in line


def test_the_wardens_read_takes_only_a_get(client, headers):
    assert client.post(WARDENS_RECORD, json={}, headers=headers()).status_code == 405
