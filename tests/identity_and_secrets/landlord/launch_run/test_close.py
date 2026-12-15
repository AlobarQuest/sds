"""The landlord caller's ask to close a launch's network for good: closed, gone, refused, or
couldn't check."""

from typing import Any

import pytest

from sds.identity_and_secrets.landlord_launch import ENDED_STATUS
from sds.identity_and_secrets.landlord_launch_run import (
    CLOSE_PATH,
    CLOSED_STATUS,
    Close,
    CloseAnswer,
)
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    Refusal,
)
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, HOST, reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH, OTHER_LAUNCH


@pytest.mark.usefixtures("launched")
def test_closed_gives_nothing_more(close, landlord):
    answer = close()
    assert answer.answer is Close.CLOSED
    assert (answer.refusal, answer.reason) == (None, "")
    assert LAUNCH in landlord.closed


def test_the_ask_is_one_post_naming_only_the_launch_with_the_credential_in_its_header(
    close, landlord
):
    landlord.answer(reply(CLOSED_STATUS, {"launch": LAUNCH}))
    close()
    [sent] = landlord.sent
    assert (sent.method, sent.host, sent.path) == ("POST", HOST, CLOSE_PATH)
    assert sent.json == {"launch": LAUNCH}
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"


@pytest.mark.usefixtures("launched")
def test_a_launch_removed_is_gone(close, caller):
    caller.remove_launch(LAUNCH)
    assert close().answer is Close.GONE


def test_gone_is_exactly_the_launch_asked(close, landlord):
    landlord.answer(reply(ENDED_STATUS, {"launch": LAUNCH}))
    assert close().answer is Close.GONE


def test_a_launch_the_landlord_didnt_create_for_this_client_is_refused(close, landlord):
    answer = close(OTHER_LAUNCH)
    assert answer.answer is Close.REFUSED
    assert answer.refusal is Refusal.NOT_ON_THE_LIST
    assert len(landlord.sent) == 1


@pytest.mark.parametrize(
    "launch", ["", "Launch-1", "-launch", "launch_1", "a/launch", "a" * 64, 7, None]
)
def test_a_launch_name_of_the_wrong_shape_is_refused_and_nothing_is_read_or_sent(
    close, landlord, placed, launch
):
    answer = close(launch)
    assert answer.answer is Close.REFUSED
    assert answer.refusal is Refusal.NOT_A_NAME
    assert landlord.sent == []
    assert placed.reads == 0


@pytest.mark.parametrize(
    ("answer", "says"),
    [
        (CredentialAnswer(Read.NOT_THERE), "isn't there"),
        (CredentialAnswer(Read.COULDNT_CHECK, reason="the file can't be read"), "couldn't be read"),
        ("not an answer", "isn't an answer"),
    ],
)
def test_a_credential_that_isnt_the_value_couldnt_check_and_sends_nothing(
    close, landlord, placed, answer, says
):
    placed.answer = answer
    result = close()
    assert result.answer is Close.COULDNT_CHECK
    assert says in result.reason
    assert landlord.sent == []


def test_a_credential_source_that_raises_couldnt_check_naming_only_the_type(
    close, landlord, placed
):
    placed.raises = OSError("the placed file at /a/made-up/path")
    result = close()
    assert result.answer is Close.COULDNT_CHECK
    assert "OSError" in result.reason
    assert "made-up/path" not in result.reason
    assert landlord.sent == []


def test_no_answer_couldnt_check(close, landlord):
    landlord.raises = TimeoutError("timed out")
    result = close()
    assert result.answer is Close.COULDNT_CHECK
    assert "no answer" in result.reason
    assert len(landlord.sent) == 1


@pytest.mark.usefixtures("guard_refuses")
def test_the_guard_refusing_the_ask_couldnt_check(close, landlord):
    result = close()
    assert result.answer is Close.COULDNT_CHECK
    assert "the guard refused" in result.reason
    assert landlord.sent == []


@pytest.mark.parametrize("status", [201, 202, 204, 400, 401, 404, 409, 429, 500, 503])
def test_a_status_the_contract_doesnt_name_couldnt_check(close, landlord, status):
    landlord.answer(reply(status, {"launch": LAUNCH}))
    result = close()
    assert result.answer is Close.COULDNT_CHECK
    assert str(status) in result.reason


def test_the_refusal_is_the_one_the_contract_gives(close, landlord):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}))
    assert close().refusal is Refusal.NOT_ON_THE_LIST


@pytest.mark.usefixtures("launched")
def test_an_answer_is_never_read_as_true_or_false(close):
    with pytest.raises(TypeError):
        bool(close())
    with pytest.raises(TypeError):
        bool(Close.CLOSED)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": "closed"},
        {"answer": Close.CLOSED, "reason": "x"},
        {"answer": Close.CLOSED, "refusal": Refusal.NOT_A_NAME},
        {"answer": Close.GONE, "refusal": Refusal.NOT_ON_THE_LIST},
        {"answer": Close.REFUSED},
        {"answer": Close.REFUSED, "refusal": "not_a_name"},
        {"answer": Close.REFUSED, "refusal": Refusal.NOT_A_NAME, "reason": "x"},
        {"answer": Close.COULDNT_CHECK},
        {"answer": Close.COULDNT_CHECK, "reason": " "},
        {"answer": Close.COULDNT_CHECK, "reason": 7},
        {"answer": Close.COULDNT_CHECK, "reason": "x", "refusal": Refusal.NOT_ON_THE_LIST},
    ],
)
def test_an_answer_holds_only_what_its_kind_gives(fields: dict[str, Any]):
    with pytest.raises(ValueError):
        CloseAnswer(**fields)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": Close.CLOSED},
        {"answer": Close.GONE},
        {"answer": Close.REFUSED, "refusal": Refusal.NOT_ON_THE_LIST},
        {"answer": Close.COULDNT_CHECK, "reason": "the landlord gave no answer"},
    ],
)
def test_each_kind_of_answer_can_be_made_with_what_it_gives(fields: dict[str, Any]):
    assert CloseAnswer(**fields).answer is fields["answer"]
