"""The landlord caller's ask to remove a launch: removed, already gone, refused, or couldn't
check."""

from typing import Any

import pytest

from sds.identity_and_secrets.landlord_launch import (
    ENDED_STATUS,
    REMOVE_PATH,
    REMOVE_STATUS,
    Remove,
    RemoveAnswer,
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


def test_removed_gives_the_launch_removed(started, remove):
    answer = remove()
    assert answer.answer is Remove.REMOVED
    assert answer.launch == LAUNCH
    assert (answer.refusal, answer.reason) == (None, "")


def test_the_ask_is_one_post_naming_only_the_launch_with_the_credential_in_its_header(
    remove, landlord
):
    landlord.answer(reply(REMOVE_STATUS, {"launch": LAUNCH}))
    remove()
    [sent] = landlord.sent
    assert (sent.method, sent.host, sent.path) == ("POST", HOST, REMOVE_PATH)
    assert sent.json == {"launch": LAUNCH}
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"


def test_a_launch_removed_before_or_by_its_time_limit_is_already_gone(remove, landlord):
    landlord.answer(reply(ENDED_STATUS, {"launch": LAUNCH}))
    answer = remove()
    assert answer.answer is Remove.ALREADY_GONE
    assert answer.launch == LAUNCH


def test_a_launch_the_landlord_didnt_create_for_this_client_is_refused(remove, landlord):
    answer = remove(OTHER_LAUNCH)
    assert answer.answer is Remove.REFUSED
    assert answer.refusal is Refusal.NOT_ON_THE_LIST
    assert answer.launch is None
    assert len(landlord.sent) == 1


@pytest.mark.parametrize(
    "launch", ["", "Launch-1", "-launch", "launch_1", "a/launch", "a" * 64, 7, None]
)
def test_a_launch_name_of_the_wrong_shape_is_refused_and_nothing_is_read_or_sent(
    remove, landlord, placed, launch
):
    answer = remove(launch)
    assert answer.answer is Remove.REFUSED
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
    remove, landlord, placed, answer, says
):
    placed.answer = answer
    result = remove()
    assert result.answer is Remove.COULDNT_CHECK
    assert says in result.reason
    assert landlord.sent == []


def test_a_credential_source_that_raises_couldnt_check_naming_only_the_type(
    remove, landlord, placed
):
    placed.raises = OSError("the placed file at /a/made-up/path")
    result = remove()
    assert result.answer is Remove.COULDNT_CHECK
    assert "OSError" in result.reason
    assert "made-up/path" not in result.reason
    assert landlord.sent == []


def test_no_answer_couldnt_check(remove, landlord):
    landlord.raises = TimeoutError("timed out")
    result = remove()
    assert result.answer is Remove.COULDNT_CHECK
    assert "no answer" in result.reason
    assert len(landlord.sent) == 1


@pytest.mark.usefixtures("guard_refuses")
def test_the_guard_refusing_the_ask_couldnt_check(remove, landlord):
    result = remove()
    assert result.answer is Remove.COULDNT_CHECK
    assert "the guard refused" in result.reason
    assert landlord.sent == []


@pytest.mark.parametrize("status", [201, 202, 204, 400, 401, 404, 409, 429, 500, 503])
def test_a_status_the_contract_doesnt_name_couldnt_check(remove, landlord, status):
    landlord.answer(reply(status, {"launch": LAUNCH}))
    result = remove()
    assert result.answer is Remove.COULDNT_CHECK
    assert str(status) in result.reason
    assert result.launch is None


def test_the_refusal_is_the_one_the_contract_gives(remove, landlord):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}))
    assert remove().refusal is Refusal.NOT_ON_THE_LIST


def test_an_answer_is_never_read_as_true_or_false(started, remove):
    with pytest.raises(TypeError):
        bool(remove())
    with pytest.raises(TypeError):
        bool(Remove.REMOVED)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": "removed", "launch": LAUNCH},
        {"answer": Remove.REMOVED},
        {"answer": Remove.ALREADY_GONE},
        {"answer": Remove.REMOVED, "launch": "Not A Name"},
        {"answer": Remove.ALREADY_GONE, "launch": 7},
        {"answer": Remove.REMOVED, "launch": LAUNCH, "reason": "x"},
        {"answer": Remove.REMOVED, "launch": LAUNCH, "refusal": Refusal.NOT_A_NAME},
        {"answer": Remove.REFUSED},
        {"answer": Remove.REFUSED, "refusal": "not_a_name"},
        {"answer": Remove.REFUSED, "refusal": Refusal.NOT_A_NAME, "launch": LAUNCH},
        {"answer": Remove.COULDNT_CHECK},
        {"answer": Remove.COULDNT_CHECK, "reason": " "},
        {"answer": Remove.COULDNT_CHECK, "reason": 7},
        {"answer": Remove.COULDNT_CHECK, "reason": "x", "launch": LAUNCH},
        {"answer": Remove.COULDNT_CHECK, "reason": "x", "refusal": Refusal.NOT_ON_THE_LIST},
    ],
)
def test_an_answer_holds_only_what_its_kind_gives(fields: dict[str, Any]):
    with pytest.raises(ValueError):
        RemoveAnswer(**fields)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": Remove.REMOVED, "launch": LAUNCH},
        {"answer": Remove.ALREADY_GONE, "launch": LAUNCH},
        {"answer": Remove.REFUSED, "refusal": Refusal.NOT_ON_THE_LIST},
        {"answer": Remove.COULDNT_CHECK, "reason": "the landlord gave no answer"},
    ],
)
def test_each_kind_of_answer_can_be_made_with_what_it_gives(fields: dict[str, Any]):
    assert RemoveAnswer(**fields).answer is fields["answer"]
