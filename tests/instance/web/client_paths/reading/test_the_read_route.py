"""The client's reads, `GET /record`, a page of the works, and `GET /record/work`, one work: what
`sds.record.read_the_record` gives, on the wire.

Each test reads a database of its own, through a record that adds works and gives pages. The client
is `tests/record/reading/conftest.py`'s `client-1`, with `member-1`.
"""

import secrets
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from sds.members_and_directives.coverage import Unread
from sds.orchestrator.entries import Cancelled, Moved
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.rows import row_of
from sds.record.samples import VERSION
from tests.decide.conftest import requested
from tests.instance.web.client_paths.conftest import (
    A_PAGE,
    ONE_WORK,
    CantCheck,
    CountsCalls,
    WatchesTheBody,
)
from tests.orchestrator.conftest import START
from tests.record.reading.conftest import (
    PORTFOLIO,
    asked_for,
    requested_by_another,
    something_happened,
)

COULDNT_CHECK = {"taken": "couldn't check"}
LOGIN_REFUSED = {"taken": "refused", "refusal": "LOGIN_REFUSED"}
NO_SUCH_WORK = {"taken": "refused", "refusal": "NO_SUCH_WORK"}


def test_an_empty_record_gives_no_work(read):
    response = read()
    assert (response.status_code, response.json()) == (
        200,
        {
            "page": 1,
            "pages": 1,
            "waiting": [],
            "works": [],
            "unread": [],
            "onboardings": [],
            "exposures": [],
        },
    )


def test_works_come_newest_first_with_their_member_and_whom_they_wait_for(read, make_flow):
    later = make_flow("work-a")
    later.start = later.now = START.replace(hour=2)
    asked_for(later)
    asked_for(make_flow("work-b"))
    works = read().json()["works"]
    assert [work["work"] for work in works] == ["work-a", "work-b"]
    assert works[0] == {
        "work": "work-a",
        "title": "Request for member-1: Add a page that lists the open invoices",
        "member": "member-1",
        "waits_for": "the client",
    }


def test_one_work_is_given_with_its_client_and_member(read_one, make_flow):
    asked_for(make_flow("work-a"))
    work = read_one("work-a")
    assert (work["work"], work["member"]) == (
        "work-a",
        {"client": "client-1", "name": "member-1"},
    )


def test_each_entry_is_its_row_with_its_time_in_iso_8601_with_its_zone(
    read_one, readable, make_flow
):
    asked_for(make_flow("work-a"))
    rows = [row_of(entry) for entry in readable.entries("work-a")]
    wire = read_one("work-a")["entries"]
    assert [sent | {"at": datetime.fromisoformat(sent["at"])} for sent in wire] == rows
    assert all(datetime.fromisoformat(sent["at"]).tzinfo is not None for sent in wire)


def test_where_it_stands_is_its_stage_round_and_whether_its_done(read_one, make_flow):
    asked_for(make_flow("work-a"))
    assert read_one("work-a")["place"] == {
        "stage": "Decide",
        "round": 1,
        "finished": False,
        "stopped": False,
        "cancelled": False,
        "closed": False,
        "merged_but_not_deployed": False,
        "setting_changed_but_not_deployed": [],
        "runs_while_the_branch_catches_up": None,
        "may_accept": False,
        "refusal": "NOT_WAITING",
        "may_do": ["cancel"],
    }


def test_a_cancelled_work_says_so(read_one, make_flow):
    flow = asked_for(make_flow("work-a"))
    flow.record.add(
        Cancelled(work=flow.work, stage=Stage.DECIDE, round=1, by=flow.client, at=flow.now)
    )
    assert read_one("work-a")["place"]["cancelled"] is True


def test_a_work_not_yet_in_the_flow_has_no_place(read_one, make_flow):
    flow = make_flow("work-a")
    flow.record.add(requested(flow))
    assert read_one("work-a")["place"] is None


def test_an_answerable_version_says_so_with_its_fingerprint(read_one, make_flow):
    asked_for(make_flow("work-a"))
    assert read_one("work-a")["versions"] == [
        {
            "number": 1,
            "content": VERSION.content(),
            "fingerprint": str(fingerprint(VERSION)),
            "may_answer": True,
            "refusal": None,
        }
    ]


def test_the_answer_path_takes_the_version_as_the_read_gives_it(
    application_with, readable, headers, make_flow
):
    asked_for(make_flow("work-a"))
    client = application_with(record=readable, members=lambda: PORTFOLIO)
    work = client.get(ONE_WORK, headers=headers()).json()["work"]
    [version] = work["versions"]
    answer = {
        "work": work["work"],
        "number": version["number"],
        "fingerprint": version["fingerprint"],
        "answer": "approve",
    }
    response = client.post("/answers", json=answer, headers=headers())
    assert response.json() == {"taken": "stored"}


def test_a_version_the_client_cant_answer_names_why(read_one, make_flow):
    something_happened(make_flow("work-a"))
    [version] = read_one("work-a")["versions"]
    assert (version["may_answer"], version["refusal"]) == (False, "NOT_ASKED")


def test_a_version_whose_answer_couldnt_be_read_names_only_the_class(read_one, make_flow):
    flow = make_flow("work-a")
    flow.stages[Stage.INTAKE].default_facts = False
    asked_for(flow)
    [version] = read_one("work-a")["versions"]
    assert (version["may_answer"], version["refusal"]) == (False, "CouldntRead")


def test_an_unread_work_is_given_by_its_name_and_why(read, make_flow, readable):
    asked_for(make_flow("work-a"))
    instance = make_flow("work-b").instance
    readable.add(Moved(work="work-b", stage=Stage.INTAKE, round=1, by=instance, at=START))
    body = read().json()
    assert [work["work"] for work in body["works"]] == ["work-a"]
    assert body["unread"] == [{"work": "work-b", "why": "FIRST_ENTRY"}]


def test_a_work_about_another_clients_member_is_a_line_that_names_nothing(read, make_flow):
    asked_for(make_flow("work-a"))
    requested_by_another(make_flow("work-b"))
    response = read()
    body = response.json()
    assert (response.status_code, body["unread"]) == (200, [{"work": "a work", "why": "NOT_SHOWN"}])
    assert [work["work"] for work in body["works"]] == ["work-a"]
    assert "work-b" not in response.text and "client-2" not in response.text


@pytest.mark.parametrize("members", [Unread("made-up reason"), "not a portfolio"])
def test_unread_members_are_couldnt_check(read, make_flow, members):
    asked_for(make_flow("work-a"))
    response = read(members=lambda: members)
    assert (response.status_code, response.json()) == (503, COULDNT_CHECK)


def test_members_that_raise_are_couldnt_check(read):
    def members():
        raise ConnectionError("made-up failure")

    response = read(members=members)
    assert (response.status_code, response.json()) == (503, COULDNT_CHECK)


def test_a_checker_that_couldnt_check_is_couldnt_check(read):
    response = read(checker=CantCheck())
    assert (response.status_code, response.json()) == (503, COULDNT_CHECK)


@pytest.mark.parametrize(
    "asked",
    ["", "?page=", "?page=0", "?page=-1", "?page=01", "?page=1.0", "?page=one", "?page=%D9%A1"]
    + ["?page=1&page=2", "?page=1000000000", "?page=%201"],
)
def test_a_page_that_isnt_one_is_a_400_in_the_error_shape_that_reads_nothing(
    read, readable, body, asked
):
    members, record = CountsCalls(PORTFOLIO), CountsCalls(readable)
    response = read(path=f"/record{asked}", members=members, record=record)
    assert response.status_code == 400
    assert body(response)["code"] == "http_400"
    assert (members.calls, record.calls) == (0, 0)


@pytest.mark.parametrize(
    "asked",
    [
        "",
        "?work=",
        "?work=work-never-added",
        "?work=work-a&work=work-a",
        "?work=work%00a",
        f"?work={'w' * 5000}",
    ],
    ids=["none", "empty", "unknown", "two", "a null character", "too long"],
)
def test_a_name_that_no_work_goes_by_is_refused(read, make_flow, asked):
    asked_for(make_flow("work-a"))
    response = read(path=f"/record/work{asked}")
    assert (response.status_code, response.json()) == (400, NO_SUCH_WORK)


def test_another_clients_work_is_never_given_by_its_name(read, make_flow):
    requested_by_another(make_flow("work-b"))
    response = read(path="/record/work?work=work-b")
    assert (response.status_code, response.json()) == (503, COULDNT_CHECK)


def test_an_unread_work_is_given_alone_by_its_name_and_why(read, make_flow, readable):
    instance = make_flow("work-b").instance
    readable.add(Moved(work="work-b", stage=Stage.INTAKE, round=1, by=instance, at=START))
    response = read(path="/record/work?work=work-b")
    assert (response.status_code, response.json()) == (
        200,
        {"work": None, "unread": {"work": "work-b", "why": "FIRST_ENTRY"}, "exposure": None},
    )


def test_an_entry_that_cant_go_on_the_wire_makes_the_read_couldnt_check(
    read, make_flow, monkeypatch
):
    asked_for(make_flow("work-a"))

    def refuses(_entry):
        raise ValueError("made-up failure")

    monkeypatch.setattr("sds.instance.web.never_shown.row_of", refuses)
    response = read(path=ONE_WORK)
    assert (response.status_code, response.json()) == (503, COULDNT_CHECK)


def test_a_row_that_isnt_json_makes_the_read_couldnt_check(read, make_flow, monkeypatch):
    asked_for(make_flow("work-a"))

    def not_json(entry):
        return row_of(entry) | {"round": float("nan")}

    monkeypatch.setattr("sds.instance.web.never_shown.row_of", not_json)
    response = read(path=ONE_WORK)
    assert (response.status_code, response.json()) == (503, COULDNT_CHECK)


@pytest.mark.parametrize(
    "authorization", [None, "", "Bearer", "Basic bWFkZS11cA==", "made-up-token", "Bearer made-up"]
)
def test_a_missing_non_bearer_or_refused_token_reads_neither_members_nor_record(
    read, readable, authorization, headers
):
    members, record = CountsCalls(PORTFOLIO), CountsCalls(readable)
    response = read(headers(authorization=authorization), members=members, record=record)
    assert (response.status_code, response.json()) == (400, LOGIN_REFUSED)
    assert (members.calls, record.calls) == (0, 0)


@pytest.mark.parametrize(
    "sent_credential", [None, "", " made-up ", "made-up-wrong-credential"], ids=repr
)
def test_a_credential_that_doesnt_open_is_403_before_the_token(
    read, headers, checker, body, sent_credential
):
    if sent_credential == "made-up-wrong-credential":
        sent_credential = f"{sent_credential}-{secrets.token_hex(16)}"
    response = read(headers(credential=sent_credential))
    assert response.status_code == 403
    assert body(response)["code"] == "http_403"
    assert checker.asked == []


def test_the_read_route_never_reads_a_body(
    application_with, readable, headers, checker, token, make_flow
):
    asked_for(make_flow("work-a"))
    watched = WatchesTheBody(application_with(record=readable, members=lambda: PORTFOLIO).app)
    response = TestClient(watched).request("GET", A_PAGE, content=b"{" * 4096, headers=headers())
    assert response.status_code == 200
    assert watched.reads == 0
    assert checker.asked == [token]


def test_the_read_is_logged_by_its_answer(read, make_flow, capsys):
    asked_for(make_flow("work-a"))
    read()
    [line] = [line for line in capsys.readouterr().out.splitlines() if "path=/record" in line]
    assert "client path read" in line
    assert "works=1" in line


def test_a_read_that_raises_is_couldnt_check_named_by_type_only(
    read, make_flow, monkeypatch, capsys
):
    asked_for(make_flow("work-a"))

    def raises(*_asked):
        raise ValueError("made-up text of an entry")

    monkeypatch.setattr("sds.instance.web.record_read.read_a_page", raises)
    response = read()
    assert (response.status_code, response.json()) == (503, COULDNT_CHECK)
    out = capsys.readouterr().out
    assert "ValueError" in out
    assert "made-up text of an entry" not in out


def test_the_works_are_never_kept_in_a_cache(read, make_flow):
    asked_for(make_flow("work-a"))
    assert read().headers["Cache-Control"] == "no-store"


def test_an_unread_works_error_goes_in_the_log_only(read, readable, make_flow, capsys):
    asked_for(make_flow("work-a"))
    asked_for(make_flow("work-b"))

    class RaisesForOne:
        def page(self, number, people, arrived_before):
            return readable.page(number, people, arrived_before)

        def entries(self, work):
            if work == "work-b":
                raise ConnectionError("made-up text of an entry")
            return readable.entries(work)

        def add(self, entry):
            readable.add(entry)

    response = read(record=RaisesForOne())
    assert response.json()["unread"] == [{"work": "work-b", "why": "ENTRIES"}]
    assert "ConnectionError" not in response.text
    [line] = [line for line in capsys.readouterr().out.splitlines() if "work unread" in line]
    assert "why=ENTRIES" in line
    assert "error=ConnectionError" in line
    assert "made-up text of an entry" not in line
