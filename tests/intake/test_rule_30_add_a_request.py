"""Rule 30 on the "add a request" path: the token, then the request, is checked before the record
sees it. The text is stored as typed."""

from datetime import datetime

import pytest

from sds.intake.add_a_request import REQUEST_TEXT_BYTES, add_a_request
from sds.intake.answers import Refusal, Taken
from sds.record.samples import NOON


class Asked:
    """A checker that keeps each token it's asked about, and answers as `inner` does."""

    def __init__(self, inner):
        self.inner = inner
        self.tokens = []

    def check(self, token):
        self.tokens.append(token)
        return self.inner.check(token)


WRONG = {
    "a name that isn't text": {"name": 7},
    "a blank name": {"name": " \t"},
    "an empty name": {"name": ""},
    "a text that isn't text": {"text": b"Add a page."},
    "a blank text": {"text": " \n "},
    "an empty text": {"text": ""},
    "a time that isn't a time": {"at": "2026-01-01T12:00:00+00:00"},
    "a time without a zone": {"at": NOON.replace(tzinfo=None)},
}


@pytest.mark.parametrize("changes", WRONG.values(), ids=WRONG.keys())
def test_rule_30_a_field_of_the_wrong_type_or_blank_is_refused_before_the_record_sees_it(
    work_spy, checker, asked, changes
):
    answer = add_a_request(work_spy, checker, asked(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert work_spy.calls == []


def test_rule_30_something_that_isnt_a_request_is_refused_and_no_token_is_checked(
    work_spy, checker, asked
):
    asking = Asked(checker)
    for arrived in (None, "Add a page.", vars(asked()), asked(token=asked().token.reveal())):
        answer = add_a_request(work_spy, asking, arrived)
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.NOT_A_REQUEST
    assert asking.tokens == []
    assert work_spy.calls == []


def test_rule_30_the_token_is_checked_before_the_request(work_spy, checker, login_service, asked):
    expired = login_service.token(login_service.claims(exp=1))
    answer = add_a_request(work_spy, checker, asked(text=" ", token=expired))
    assert answer.refusal is Refusal.LOGIN_REFUSED
    assert work_spy.calls == []


@pytest.mark.parametrize(
    "changes",
    [
        {"text": "Add a page.\x00"},
        {"text": "Add a page \ud800"},
        {"name": "request\x00"},
        {"name": "request \ud800"},
        {"name": "é" * 257},
        {"text": "a" * (REQUEST_TEXT_BYTES + 1)},
        {"text": "é" * (REQUEST_TEXT_BYTES // 2 + 1)},
    ],
    ids=[
        "a NUL in its text",
        "half a pair in its text",
        "a NUL in its name",
        "half a pair in its name",
        "a name too long for the record's index",
        "a text past the cap",
        "a text past the cap in bytes",
    ],
)
def test_rule_30_what_the_record_cant_keep_is_refused_by_name_before_the_record_sees_it(
    work_spy, checker, asked, changes
):
    answer = add_a_request(work_spy, checker, asked(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_BE_KEPT
    assert "too big" not in answer.reason
    assert work_spy.calls == []


def test_rule_30_a_text_at_the_cap_is_stored(work_record, checker, asked):
    request = asked(text="a" * REQUEST_TEXT_BYTES)
    assert add_a_request(work_record, checker, request).taken is Taken.STORED


def test_rule_30_the_text_is_stored_as_typed(postgres_work_record, checker, asked):
    typed = '  Add a page:\n\t"é", \U0001f600, \\, and a blank line\n\n'
    request = asked(text=typed, at=datetime(2026, 1, 1, 7, 30, tzinfo=NOON.tzinfo))
    assert add_a_request(postgres_work_record, checker, request).taken is Taken.STORED
    [entry] = postgres_work_record.entries(request.name)
    assert entry.text == typed
    assert entry.at == request.at
